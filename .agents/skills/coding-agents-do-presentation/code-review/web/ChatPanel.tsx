import React,{useEffect,useRef} from "react"
import type {ChatTranscript} from "../api/contract"
import {PageContent} from "./PresentationDrawer"

export function ChatPanel({messages,draft,setDraft,send,enabled,error}:ChatTranscript & {
  draft:string,setDraft:(text:string)=>void,send:()=>void,enabled:boolean,error:string
}){
  const log=useRef<HTMLDivElement>(null)
  useEffect(()=>{if(log.current)log.current.scrollTop=log.current.scrollHeight},[messages])
  return <div className="chat">
    <div className="chat-log" role="log" aria-label="Chat messages" ref={log}>
      {messages.map(message=><div key={message.timestamp} className="chat-turn">
        <strong>You</strong><pre>{message.text}</pre>
        {message.html===undefined ? <small>Waiting for reply…</small> :
          <><strong>Reply</strong><PageContent html={message.html}/></>}
      </div>)}
    </div>
    <form onSubmit={e=>{e.preventDefault();send()}}>
      <textarea aria-label="Chat message" placeholder="Write a message…" value={draft} onChange={e=>setDraft(e.target.value)}/>
      {error&&<p role="alert">{error}</p>}
      <button disabled={!enabled||!draft.trim()}>Send</button>
    </form>
  </div>
}
