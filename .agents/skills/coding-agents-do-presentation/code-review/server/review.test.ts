import { readFile } from "node:fs/promises"
import test,{type TestContext} from "node:test"
import assert from "node:assert/strict"
import { execFileSync,spawn } from "node:child_process"
import { createInterface } from "node:readline"
import { once } from "node:events"
import { mkdtempSync,writeFileSync,rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { Effect } from "effect"
import WebSocket from "ws"
import { snapshot } from "./repository"
import { Incoming } from "../api/contract"
import { hunks,paired } from "../web/hunks"

function fixture(t:TestContext){
  const root=mkdtempSync(join(tmpdir(),"review-test-"))
  t.after(()=>rmSync(root,{recursive:true,force:true}))
  const git=(...args:string[])=>execFileSync("git",args,{cwd:root})
  const write=(path:string,text:string)=>writeFileSync(join(root,path),text)
  git("init","-q")
  return {root,git,write}
}
test("worktree inventory, rename, deletion, ignore rules and side coordinates",async t=>{
  const {root,git,write}=fixture(t)
  write(".gitignore","*.tmp\n");write("ignored.tmp","secret");write("move","hello\n");write("gone","gone\n");write("edit","old\n")
  git("add",".")
  assert.ok((await Effect.runPromise(snapshot(root))).files.every(f=>f.status==="added"))
  git("-c","user.name=Test","-c","user.email=t@example.test","commit","-qm","base")
  git("mv","move","moved");git("rm","gone");write("edit","new\n");write("new file","hello\n")
  const {files}=await Effect.runPromise(snapshot(root))
  assert.deepEqual(files.map(f=>[f.path,f.status]),[[".gitignore","clean"],["edit","modified"],["gone","deleted"],["moved","renamed"],["new file","added"]])
  assert.equal(files[3].from,"move")
  const [row]=paired(hunks(files[1].patch)[0].lines)
  assert.deepEqual([row.left?.old,row.right?.new,row.left?.text,row.right?.text],[1,1,"old","new"])
})
test("review updates and isolated file-backed comment and chat replies",{timeout:15000},async t=>{
  const {root,write}=fixture(t)
  const server=spawn(process.execPath,["--import","tsx","server/dev.ts",root],{env:{...process.env,PORT:"15473"},stdio:["ignore","pipe","pipe"]})
  try {
    const output=createInterface({input:server.stdout})
    let directory=""
    for await (const line of output) {
      if(line.startsWith("Chat directory: "))directory=line.slice("Chat directory: ".length)
      if (line.includes(" at http://127.0.0.1:15473")) break
    }
    const ws=new WebSocket("ws://127.0.0.1:15473/rpc")
    try{
      await once(ws,"open")
      const receive=async()=>Incoming.parse(JSON.parse((await once(ws,"message"))[0].toString()))
      ws.send(JSON.stringify({jsonrpc:"2.0",id:1,method:"review.get"}))
      assert.ok("result" in await receive())
      const session=crypto.randomUUID()
      const location={path:"file",line:1,side:"old",lineText:"😀".repeat(1001)}
      ws.send(JSON.stringify({jsonrpc:"2.0",id:2,method:"comment.add",params:{...location,session,content:"why?"}}))
      const result=await receive()
      assert.ok("result" in result && result.result && "comments" in result.result)
      const [comment]=result.result.comments
      assert.equal(await readFile(join(directory,comment.timestamp),"utf8"),
        'File: "file"\nVersion: old\nLine: 1\nLine text: '+"😀".repeat(1000)+"\n\nwhy?")
      write("file","updated\n")
      const event=await receive()
      assert.ok("method" in event && event.method==="review.updated" && event.params.files[0].patch.includes("+updated"))
      const text="  Review this change\n"
      ws.send(JSON.stringify({jsonrpc:"2.0",id:3,method:"chat.send",params:{session,text}}))
      const accepted=await receive()
      assert.ok("result" in accepted && accepted.result && "messages" in accepted.result)
      const [message]=accepted.result.messages
      assert.match(message.timestamp,/^\d+$/)
      assert.equal(await readFile(join(directory,message.timestamp),"utf8"),text)
      const reply=receive()
      const html="<strong>Review complete</strong>"
      writeFileSync(join(directory,message.timestamp+".reply"),html)
      const update=await reply
      assert.ok("method" in update && update.method==="chat.updated")
      assert.deepEqual(update.params.messages,[{...message,html}])
      const commentReply=receive()
      writeFileSync(join(directory,comment.timestamp+".reply"),"<b>Inline only</b>")
      const inline=await commentReply
      assert.ok("method" in inline && inline.method==="comment.updated")
      assert.deepEqual(inline.params.comments,[{...comment,html:"<b>Inline only</b>"}])
      const upload=(body:string)=>fetch("http://127.0.0.1:15473/api/presentation",{
        method:"POST",headers:{"Content-Type":"application/toml"},body
      })
      const incoming=receive()
      // Multiline inline tables with a trailing comma are valid TOML 1.1.
      assert.equal((await upload('pages = [{\n html = "<h2>Review</h2>",\n}]')).status,204)
      const expected={jsonrpc:"2.0",method:"presentation.updated",params:{pages:[{html:"<h2>Review</h2>"}]}}
      assert.deepEqual(await incoming,expected)
      for (const invalid of ["pages = [","pages = [{html = 1}]"]) assert.equal((await upload(invalid)).status,400)
      const late=new WebSocket("ws://127.0.0.1:15473/rpc")
      try {assert.deepEqual(JSON.parse((await once(late,"message"))[0].toString()),expected)}
      finally {late.terminate()}
    }finally{ws.terminate()}
  }finally{server.kill()}
})
