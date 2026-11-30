import test from "node:test"
import assert from "node:assert/strict"
import {formatFragment,parseFragment} from "../web/fragment"

test("file and source ranges survive fragment encoding",()=>{
  const path="dir/# &+%=雪.ts"
  assert.deepEqual(parseFragment(formatFragment({path})),{path})
  for(const bounds of [{},{endLine:12},{col:3,endCol:7},{endLine:12,col:3,endCol:1},{col:2},{endCol:4}]){
    const address={path,range:{path,side:"old" as const,line:8,...bounds}}
    assert.deepEqual(parseFragment(formatFragment(address)),address)
  }
})
test("reject invalid and reversed source coordinates",()=>{
  for(const tail of ["line=0","line=2.5","line=-1","line=1&line=3","line=4&endLine=2","line=4&col=5&endCol=3","line=9007199254740992"]){
    assert.equal(parseFragment("#file=a&side=new&"+tail),undefined)
  }
})
