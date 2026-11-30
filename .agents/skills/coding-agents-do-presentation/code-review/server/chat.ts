import { mkdtemp, readFile, rename, stat, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { Effect } from "effect"
import type { Anchor, ChatTranscript, CommentTranscript } from "../api/contract.js"

type Message = ChatTranscript["messages"][number] & {anchor?:Anchor}

export const createChat = Effect.gen(function*(){
  const directory = yield* Effect.tryPromise(()=>mkdtemp(join(tmpdir(),"worktree-chat-")))
  const sessions = new Map<string, Message[]>()
  const pending = new Map<string,{session:string, message:Message, version?:string}>()
  let clock = 0
  function transcript(session:string):ChatTranscript {
    return {messages:(sessions.get(session) ?? []).filter(message=>!message.anchor)}
  }
  function comments(session:string):CommentTranscript {
    return {comments:(sessions.get(session) ?? []).flatMap(({anchor,...message})=>anchor ? [{...anchor,...message}] : [])}
  }
  function send(session:string,text:string,location?:Anchor & {lineText:string}) {
    return Effect.gen(function*(){
      clock=Math.max(Date.now(),clock+1)
      const timestamp=String(clock)
      const file=join(directory,timestamp)
      yield* Effect.tryPromise(async()=>{
        const body=location ? [
          "File: "+JSON.stringify(location.path), "Version: "+location.side, "Line: "+location.line,
          "Line text: "+Array.from(location.lineText).slice(0,1000).join(""), "", text
        ].join("\n") : text
        await writeFile(file+".tmp",body,{flag:"wx",mode:0o600})
        await rename(file+".tmp",file)
      })
      const messages=sessions.get(session) ?? []
      const anchor=location && {path:location.path,side:location.side,line:location.line}
      const message={timestamp,text,anchor}
      messages.push(message)
      messages.sort((a,b)=>Number(a.timestamp)-Number(b.timestamp))
      sessions.set(session,messages)
      pending.set(timestamp,{session,message})
      return location ? comments(session) : transcript(session)
    })
  }
  // Poll only expected replies. Waiting for stable size and mtime also handles
  // common editors that write directly to the final filename.
  function poll(notify:(session:string,comment:boolean)=>void) {
    return Effect.tryPromise(async()=>{
      for(const [timestamp,item] of pending){
        const file=join(directory,timestamp+".reply")
        try {
          const info=await stat(file)
          if(!info.isFile())continue
          const version=info.size+"/"+info.mtimeMs
          if(item.version!==version){item.version=version;continue}
          const html=await readFile(file,"utf8")
          const after=await stat(file)
          if(after.size!==info.size || after.mtimeMs!==info.mtimeMs)continue
          item.message.html=html
          pending.delete(timestamp)
          notify(item.session,!!item.message.anchor)
        } catch(error){
          if((error as NodeJS.ErrnoException).code!=="ENOENT")console.error("Reading chat reply",error)
        }
      }
    })
  }
  return {directory,transcript,comments,send,poll}
})
