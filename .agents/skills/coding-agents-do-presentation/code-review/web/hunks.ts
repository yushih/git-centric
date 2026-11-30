export type Line = {kind:"+"|"-"|" ", text:string, old?:number, new?:number}
export function hunks(patch:string){
  const result:{heading:string,lines:Line[]}[]=[]
  let old=0, next=0
  for(const raw of patch.split("\n")){
    const header=/^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(raw)
    if(header){old=Number(header[1]);next=Number(header[2]);result.push({heading:raw,lines:[]});continue}
    const h=result.at(-1), kind=raw[0]
    if(h && (kind==="+" || kind==="-" || kind===" ")){
      h.lines.push({kind,text:raw.slice(1),old:kind==="+"?undefined:old++,new:kind==="-"?undefined:next++})
    }
  }
  return result
}
export function paired(lines:Line[]){
  const rows:{left?:Line,right?:Line}[]=[]
  let left:Line[]=[],right:Line[]=[]
  function flush(){for(let i=0;i<Math.max(left.length,right.length);i++)rows.push({left:left[i],right:right[i]});left=[];right=[]}
  for(const line of lines){
    if(line.kind===" "){flush();rows.push({left:line,right:line})}
    else if(line.kind==="-")left.push(line)
    else right.push(line)
  }
  flush()
  return rows
}
