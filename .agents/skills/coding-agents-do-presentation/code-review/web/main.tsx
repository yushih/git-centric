import React,{useState,useEffect,useMemo,useRef} from "react"
import {createRoot} from "react-dom/client"
import {Incoming,Request,type Anchor,type Snapshot,type ChatTranscript,type CommentTranscript,type Presentation,type FileEntry} from "../api/contract"
import {hunks,paired,type Line} from "./hunks"
import {parseFragment,formatFragment,readTextSelection,type Address} from "./fragment"
import {PageContent} from "./PresentationDrawer"
import {ChatPanel} from "./ChatPanel"
import {ReviewDrawer,type DrawerTab} from "./ReviewDrawer"
import "./style.css"

const narrow=matchMedia("(max-width:759px)").matches
const symbols={modified:"M",added:"A",deleted:"D",renamed:"R",conflict:"!",clean:""}
type Folder={dirs:Map<string,Folder>,files:FileEntry[]}
function folder():Folder{return {dirs:new Map(),files:[]}}
function tree(files:FileEntry[]){
  const root=folder()
  for(const file of files){
    let parent=root
    for(const name of file.path.split("/").slice(0,-1)){
      if(!parent.dirs.has(name))parent.dirs.set(name,folder())
      parent=parent.dirs.get(name)!
    }
    parent.files.push(file)
  }
  return root
}
function Branch({node,selected,select}:{node:Folder,selected:string,select:(path:string)=>void}){
  return <>{[...node.dirs].map(([name,child])=><details key={name} open><summary>{name}/</summary><div className="branch"><Branch node={child} selected={selected} select={select}/></div></details>)}
  {node.files.map(f=><button className={'file '+f.status} aria-current={selected===f.path} title={f.from?f.from+' → '+f.path:f.path} key={f.path} onClick={()=>select(f.path)}><span>{f.path.split("/").at(-1)}</span><b aria-label={f.status}>{symbols[f.status]}</b></button>)}</>
}
function App(){
  const [presentation,setPresentation]=useState<Presentation>()
  const [tab,setTab]=useState<DrawerTab>("Files")
  const drawerChosen=useRef(false)
  const [review,setReview]=useState<Snapshot>(),[hash,setHash]=useState(location.hash)
  const address=useMemo(()=>parseFragment(hash),[hash])
  const path=address?.path, range=address?.range
  const dragged=useRef(false)
  const section=useRef<HTMLElement>(null)
  function navigate(next:Address){
    const fragment=formatFragment(next)
    if(fragment!==location.hash)history.pushState(null,"",fragment)
    setHash(fragment)
  }
  useEffect(()=>{
    function restore(){if(matchMedia("(max-width:759px)").matches)setOpen(false);setHash(location.hash);setAnchor(undefined);setNotice("");setIndex(0)}
    window.addEventListener("hashchange",restore)
    return ()=>window.removeEventListener("hashchange",restore)
  },[])
  const [split,setSplit]=useState(!narrow),[open,setOpen]=useState(!narrow)
  const [status,setStatus]=useState("Connecting"),[index,setIndex]=useState(0)
  const [anchor,setAnchor]=useState<Anchor & {lineText:string}>(),[content,setContent]=useState(""),[notice,setNotice]=useState("")
  const [comments,setComments]=useState<CommentTranscript["comments"]>([])
  const commentRequest=useRef<number|null>(null)
  const draftVersion=useRef(0)
  const sentVersion=useRef(0)
  const [pending,setPending]=useState(false)
  const [chatSession]=useState(()=>crypto.randomUUID())
  const [messages,setMessages]=useState<ChatTranscript["messages"]>([])
  const [draft,setDraft]=useState(""),[chatError,setChatError]=useState("")
  const [sending,setSending]=useState(false)
  const chatRequest=useRef<{id:number,text:string}|null>(null)
  function sendChat(){
    const ws=socket.current
    if(ws?.readyState!==WebSocket.OPEN || chatRequest.current || !draft.trim())return
    const id=++sequence.current
    chatRequest.current={id,text:draft}
    setSending(true);setChatError("")
    ws.send(JSON.stringify(Request.parse({jsonrpc:"2.0",id,method:"chat.send",params:{session:chatSession,text:draft}})))
  }
  const socket=useRef<WebSocket|null>(null),sequence=useRef(0)
  useEffect(()=>{
    let active=true,timer:ReturnType<typeof setTimeout>
    function connect(){
      const ws=new WebSocket('ws://'+location.host+'/rpc')
      socket.current=ws
      ws.onopen=()=>{ws.send(JSON.stringify(Request.parse({jsonrpc:"2.0",id:++sequence.current,method:"comment.open",params:{session:chatSession}})));ws.send(JSON.stringify(Request.parse({jsonrpc:"2.0",id:++sequence.current,method:"chat.open",params:{session:chatSession}})));setPresentation(undefined);setStatus("Connected");ws.send(JSON.stringify(Request.parse({jsonrpc:"2.0",id:++sequence.current,method:"review.get"})))}
      ws.onmessage=e=>{
        const msg=Incoming.parse(JSON.parse(e.data))
        if("method" in msg && msg.method==="presentation.updated"){setPresentation(msg.params);if(!drawerChosen.current){setTab("Presentation");setOpen(true)}return}
        if("method" in msg && msg.method==="chat.updated"){setMessages(msg.params.messages);return}
        if("method" in msg && msg.method==="comment.updated"){setComments(msg.params.comments);return}
        if("id" in msg && commentRequest.current!==null && msg.id===commentRequest.current){
          commentRequest.current=null;setPending(false)
          if("error" in msg){setNotice(msg.error.message);return}
          if(draftVersion.current===sentVersion.current)setContent("")
        }
        if("result" in msg && msg.result && "comments" in msg.result){setComments(msg.result.comments);return}
        const sent=chatRequest.current
        if(sent && "id" in msg && msg.id===sent.id){
          chatRequest.current=null;setSending(false)
          if("error" in msg){setChatError(msg.error.message);return}
          setDraft(current=>current===sent.text?"":current)
        }
        if("result" in msg && msg.result && "messages" in msg.result){setMessages(msg.result.messages);return}
        if("error" in msg){setPending(false);setNotice(msg.error.message);return}
        const data="params" in msg?msg.params:msg.result
        if(data && "files" in data)setReview(data)

      }
      ws.onclose=()=>{if(active){commentRequest.current=null;if(chatRequest.current){chatRequest.current=null;setSending(false);setChatError("Connection interrupted. Check the conversation before resending.")}setPending(false);setStatus("Reconnecting");timer=setTimeout(connect,1000)}}
    }
    connect();return ()=>{active=false;clearTimeout(timer);socket.current?.close()}
  },[])
  const files=review?.files
  const directory=useMemo(()=>tree(files??[]),[files])
  const selected=path ? files?.find(f=>f.path===path) : files?.find(f=>f.status!=="clean")??files?.[0]
  const blocks=useMemo(()=>hunks(selected?.patch??""),[selected])
  const stops=useMemo(()=>files?.flatMap(f=>Array.from({length:f.status==="clean"?0:Math.max(1,hunks(f.patch).length)},(_,i)=>({path:f.path,i})))??[],[files])
  const linkedIndex=range ? blocks.findIndex(h=>h.lines.some(l=>l[range.side]===range.line)) : -1
  const activeIndex=linkedIndex>=0?linkedIndex:index
  const position=stops.findIndex(s=>s.path===selected?.path && s.i===Math.min(activeIndex,Math.max(0,blocks.length-1)))
  function choose(p:string,i=0){navigate({path:p});setIndex(i);setAnchor(undefined);setContent("");setNotice("");if(matchMedia("(max-width:759px)").matches)setOpen(false)}
  useEffect(()=>{
    if(!range){document.getElementById('hunk-'+index)?.scrollIntoView({block:"nearest"});return}
    section.current?.querySelector('.selection-start')?.scrollIntoView({block:"nearest"})
  },[hash,index,split,selected?.patch])
  function captureSelection(){
    const selection=window.getSelection()
    if(!selected || !selection || selection.isCollapsed)return false
    const picked=readTextSelection(selected.path,selection)
    if(picked){navigate({path:selected.path,range:picked});setAnchor(undefined);setNotice("")}
    return true
  }
  const endpointAvailable=(number:number,column?:number)=>blocks.some(h=>h.lines.some(l=>
    range && l[range.side]===number && (column===undefined || column<=l.text.length+1)))
  const unavailable=range && (!endpointAvailable(range.line,range.col) || !endpointAvailable(range.endLine??range.line,range.endCol))
  const linkError=hash && !address ? "Invalid selection link." : review && path && !selected ? "Linked file is unavailable." :
    review && unavailable ? "Linked selection is unavailable in the current diff." : ""

  function step(delta:number){const stop=stops[position+delta];if(stop)choose(stop.path,stop.i)}
  function cell(line:Line|undefined,side:"old"|"new"){
    if(!line)return <div className="blank"/>
    const number=line[side]!
    const shared=!split && line.kind===" "
    const coord=range && (shared || range.side===side) ? line[range.side] : undefined
    const last=range?.endLine??range?.line
    const highlighted=!unavailable && range && coord!==undefined && last!==undefined && coord>=range.line && coord<=last
    const start=highlighted && coord===range.line ? (range.col??1)-1 : 0
    const end=highlighted && coord===last && range.endCol ? range.endCol-1 : line.text.length
    const whole=highlighted && start===0 && end===line.text.length
    function click(){
      if(dragged.current){dragged.current=false;return}
      const target={path:selected!.path,side,line:number}
      navigate({path:target.path,range:target});draftVersion.current++;setAnchor({...target,lineText:Array.from(line!.text).slice(0,1000).join("")});setContent("");setNotice("")
    }
    return <div role="button" tabIndex={0} className={'line '+(line.kind==="+"?"plus":line.kind==="-"?"minus":"")+
      (whole?" selected-line":"")+(highlighted && coord===range.line?" selection-start":"")}
      aria-label={'Comment on '+side+' line '+number} onClick={click}
      onKeyDown={e=>{if(e.key==="Enter" || e.key===" "){e.preventDefault();dragged.current=false;click()}}}>
      <small>{number}</small><i>{line.kind}</i><code data-side={side} data-old={shared||side==="old"?line.old:undefined}
        data-new={shared||side==="new"?line.new:undefined}>{highlighted && !whole
          ? <>{line.text.slice(0,start)}<mark>{line.text.slice(start,end)}</mark>{line.text.slice(end)}</>
          : line.text}</code></div>
  }
  return <><header><strong>Worktree Review</strong><span>{review?.repository}</span><button className="drawer-toggle" aria-expanded={open} aria-controls="review-drawer" onClick={()=>{drawerChosen.current=true;setOpen(!open)}}>{open?"Hide drawer":"Show drawer"}</button><em>{status}</em></header>
  <div className="layout"><ReviewDrawer open={open} active={tab} select={next=>{drawerChosen.current=true;setTab(next)}} presentation={presentation} chat={<ChatPanel messages={messages} draft={draft} setDraft={setDraft} send={sendChat} enabled={!sending&&status==="Connected"} error={chatError}/>} >
    <Branch node={directory} selected={selected?.path??""} select={choose}/>
  </ReviewDrawer>
  <main><nav><div className="switch"><button aria-pressed={split} onClick={()=>setSplit(true)}>Split</button><button aria-pressed={!split} onClick={()=>setSplit(false)}>Inline</button></div><button disabled={position<=0} onClick={()=>step(-1)}>Previous diff</button><button disabled={position+1>=stops.length} onClick={()=>step(1)}>Next diff</button></nav>
  <section ref={section} onPointerDown={()=>{dragged.current=false}} onPointerUp={()=>{dragged.current=captureSelection()}} onKeyUp={e=>{if(e.shiftKey)captureSelection()}}><h1>{selected?.path??path??(review?"Empty repository":"Opening repository…")}</h1>{linkError&&<p role="status">{linkError}</p>}{selected&&<p>{selected.status}{selected.from&&' · moved from '+selected.from}</p>}
  {selected&&!blocks.length&&<pre>{selected.patch || (selected.status==="clean"?"No uncommitted changes.":"No text changes.")}</pre>}
  {blocks.map((h,i)=><article key={i} id={'hunk-'+i}><h3>{h.heading}</h3>{split?<><div className="pair labels"><span>HEAD</span><span>Working tree</span></div>{paired(h.lines).map((r,k)=><div className="pair" key={k}>{cell(r.left,"old")}{cell(r.right,"new")}</div>)}</>:h.lines.map((l,k)=><React.Fragment key={k}>{cell(l,l.kind==="-"?"old":"new")}</React.Fragment>)}</article>)}</section>
  {anchor&&<form onSubmit={e=>{e.preventDefault();if(socket.current?.readyState!==WebSocket.OPEN||commentRequest.current!==null)return
    const id=++sequence.current
    commentRequest.current=id;sentVersion.current=draftVersion.current
    socket.current.send(JSON.stringify(Request.parse({jsonrpc:"2.0",id,method:"comment.add",params:{...anchor,content,session:chatSession}})))
    setPending(true)}}>
  <label>Comment on {anchor.path} · {anchor.side} line {anchor.line}<textarea autoFocus value={content} onChange={e=>{draftVersion.current++;setContent(e.target.value)}}/></label><button disabled={pending||!content.trim()||status!=="Connected"}>Send comment</button> <button type="button" onClick={()=>setAnchor(undefined)}>Cancel</button>
  <div role="log" aria-label="Inline comment replies" className="comment-replies">
    {comments.filter(c=>c.path===anchor.path && c.side===anchor.side && c.line===anchor.line).map(c=><div key={c.timestamp}>
      <pre>{c.text}</pre>{c.html===undefined?<small>Waiting for reply…</small>:<PageContent html={c.html}/>}
    </div>)}
  </div></form>}
  {notice&&<output>{notice}</output>}</main></div></>
}
createRoot(document.getElementById("root")!).render(<App/>)
