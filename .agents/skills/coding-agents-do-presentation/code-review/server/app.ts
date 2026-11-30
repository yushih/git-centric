import { createServer, type RequestListener } from "node:http"
import { resolve } from "node:path"
import { Effect } from "effect"
import { WebSocketServer, WebSocket } from "ws"
import { receivePresentation } from "./presentation.js"
import { Request, PresentationUpload, type Presentation } from "../api/contract.js"
import {createChat} from "./chat.js"
import { git,snapshot } from "./repository.js"

export async function startServer(serveFrontend: RequestListener) {
  const target=resolve(process.argv[2] ?? ".")
  const root=(await Effect.runPromise(git(target,["rev-parse","--show-toplevel"]))).trimEnd()
  let current=await Effect.runPromise(snapshot(root))
  let serialized=JSON.stringify(current)
  const port=Number(process.env.PORT ?? 5173)
  const host="127.0.0.1"
  const server=createServer()
  let presentation: Presentation | undefined
  function presentationEvent(value: Presentation) {
    return JSON.stringify({jsonrpc:"2.0",method:"presentation.updated",params:value})
  }
  server.on("request",(request,response)=>{
    if(request.url?.split("?")[0] !== PresentationUpload.path) return serveFrontend(request,response)
    void receivePresentation(request,response,`http://${host}:${port}`,value=>{
      presentation=value
      const event=presentationEvent(value)
      for(const ws of sockets.clients) if(ws.readyState===WebSocket.OPEN) ws.send(event)
    })
  })
  const chat=await Effect.runPromise(createChat)
  console.log("Chat directory: "+chat.directory)
  const subscribers=new Map<WebSocket,string>()
  const sockets=new WebSocketServer({noServer:true})
  server.on("upgrade",(req,socket,head)=>{
    if(req.url!=="/rpc" || req.headers.host!==host+":"+port || (req.headers.origin && req.headers.origin!=="http://"+host+":"+port)) return socket.destroy()
    sockets.handleUpgrade(req,socket,head,ws=>sockets.emit("connection",ws))
  })
  sockets.on("connection",ws=>{
    ws.on("close",()=>subscribers.delete(ws))
    ws.on("error",console.error)
    if(presentation) ws.send(presentationEvent(presentation))
    ws.on("message",raw=>{
      let value
      const fail=(id:unknown,code:number,message:string)=>ws.send(JSON.stringify({jsonrpc:"2.0",id,error:{code,message}}))
      try { value=JSON.parse(raw.toString()) } catch {return fail(null,-32700,"Invalid JSON")}
      const req=Request.safeParse(value)
      if(!req.success){
        const valid=value?.jsonrpc==="2.0" && typeof value.method==="string"
        const known=["review.get","comment.add","comment.open","chat.open","chat.send"].includes(value?.method)
        return fail(typeof value?.id==="number" || typeof value?.id==="string"?value.id:null,valid?(known?-32602:-32601):-32600,valid?(known?"Invalid parameters":"Unknown method"):"Invalid request")
      }
      const request=req.data
      if(request.method!=="review.get"){
        const {session}=request.params
        subscribers.set(ws,session)
        const operation=(()=>{
          switch(request.method){
            case "chat.open":return Effect.succeed(chat.transcript(session))
            case "comment.open":return Effect.succeed(chat.comments(session))
            case "chat.send":return chat.send(session,request.params.text)
            case "comment.add":return chat.send(session,request.params.content,request.params)
          }
        })()
        Effect.runFork(operation.pipe(Effect.match({
          onSuccess:result=>{if(ws.readyState===WebSocket.OPEN)ws.send(JSON.stringify({jsonrpc:"2.0",id:request.id,result}))},
          onFailure:()=>{if(ws.readyState===WebSocket.OPEN)fail(request.id,-32000,"Could not write the chat message.")}
        })))
        return
      }
      ws.send(JSON.stringify({jsonrpc:"2.0",id:req.data.id,result:req.data.method==="review.get"?current:null}))
    })
  })
  const replies=chat.poll((session,comment)=>{
    const event=JSON.stringify({jsonrpc:"2.0",method:comment?"comment.updated":"chat.updated",params:comment?chat.comments(session):chat.transcript(session)})
    for(const [ws,owner] of subscribers)if(owner===session && ws.readyState===WebSocket.OPEN)ws.send(event)
  })
  Effect.runFork(replies.pipe(Effect.catchAll(Effect.logError),Effect.delay("250 millis"),Effect.forever))
  const refresh=Effect.gen(function*(){
    if(!sockets.clients.size)return
    const next=yield* snapshot(root)
    const encoded=JSON.stringify(next)
    if(encoded===serialized)return
    current=next
    serialized=encoded
    const event=JSON.stringify({jsonrpc:"2.0",method:"review.updated",params:next})
    for(const ws of sockets.clients)if(ws.readyState===WebSocket.OPEN)ws.send(event)
  })
  Effect.runFork(refresh.pipe(Effect.catchAll(Effect.logError),Effect.delay("1 second"),Effect.forever))
  server.listen(port,host,()=>console.log(`Reviewing ${root} at http://${host}:${port}`))
}
