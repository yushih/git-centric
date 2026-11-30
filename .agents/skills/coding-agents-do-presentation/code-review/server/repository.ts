import { execFile } from "node:child_process"
import { basename } from "node:path"
import { Effect } from "effect"
import type { FileEntry, Snapshot } from "../api/contract.js"

export function git(cwd:string, args:string[], allowed:number[] = []) {
  return Effect.tryPromise(() => new Promise<string>((resolve,reject) => {
    execFile("git",["--literal-pathspecs",...args],{cwd,maxBuffer:64*1024*1024},(error,stdout) => {
      if (error && !allowed.includes(Number(error.code))) reject(error)
      else resolve(stdout)
    })
  }))
}
const fields = (s:string) => s.split("\0").filter(Boolean)
export function snapshot(root:string) {
  return Effect.gen(function*(){
    const hasHead = yield* git(root,["rev-parse","--verify","-q","HEAD"],[1])
    const base = hasHead ? ["HEAD"] : []
    const paths = fields(yield* git(root,["ls-files","--cached","--others","--exclude-standard","-z"]))
    const files = new Map<string,FileEntry>(paths.map(path=>[path,{path,status:"clean",patch:""}]))
    const untracked = fields(yield* git(root,["ls-files","--others","--exclude-standard","-z"]))
    // A newly initialized repository compares against Git's canonical empty tree.
    const revision = base.length ? base : [(yield* git(root,["hash-object","-t","tree","/dev/null"])).trim()]
    const changes = fields(yield* git(root,["diff","--name-status","-z","-M",...revision,"--"]))
    const opts = ["--no-ext-diff","--no-textconv","--no-color","-M"]
    for(let i=0;i<changes.length;){
      const code=changes[i++][0], first=changes[i++]
      const path=code==="R"?changes[i++]:first
      const from=code==="R"?first:undefined
      if(from) files.delete(from)
      const patch=yield* git(root,["diff",...opts,...revision,"--",...(from?[from]:[]),path])
      const status=({R:"renamed",D:"deleted",A:"added",U:"conflict"} as const)[code as "R"|"D"|"A"|"U"] ?? "modified"
      files.set(path,{path,from,status,patch})
    }
    for(const path of untracked){
      const patch=yield* git(root,["diff","--no-index",...opts,"--","/dev/null",path],[1])
      files.set(path,{path,status:"added",patch})
    }
    return {repository:basename(root),files:[...files.values()].sort((a,b)=>a.path.localeCompare(b.path))} satisfies Snapshot
  })
}
