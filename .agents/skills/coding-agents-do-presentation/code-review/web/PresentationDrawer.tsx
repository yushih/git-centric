import React, {useEffect, useRef} from "react"
import DOMPurify from "dompurify"
import type {Presentation} from "../api/contract"

let diagramId = 0
async function loadMermaid() {
  const {default:mermaid} = await import("mermaid")
  mermaid.initialize({startOnLoad:false, securityLevel:"strict", suppressErrorRendering:true,
    flowchart:{htmlLabels:false}})
  return mermaid
}
let renderer: ReturnType<typeof loadMermaid> | undefined

export function PageContent({html}: {html:string}) {
  const container = useRef<HTMLDivElement>(null)
  useEffect(()=>{
    const host = container.current!
    const fragment = DOMPurify.sanitize(html, {
      RETURN_DOM_FRAGMENT:true, USE_PROFILES:{html:true},
      FORBID_TAGS:["style","form","input","button","textarea","select"],
      FORBID_ATTR:["style","id","name"]
    })
    host.replaceChildren(fragment)
    let active = true
    async function renderDiagram(pre: HTMLElement) {
      try {
        const mermaid = await (renderer ??= loadMermaid())
        if (!active) return
        const {svg} = await mermaid.render("presentation-diagram-"+(++diagramId), pre.textContent ?? "")
        if (active) pre.innerHTML = svg
      } catch {
        if (active) pre.before(Object.assign(document.createElement("p"), {textContent:"Could not render this diagram."}))
      }
    }
    host.querySelectorAll<HTMLElement>("pre.mermaid").forEach(pre=>void renderDiagram(pre))
    return ()=>{active=false}
  },[html])
  return <div className="page-content" ref={container}/>
}

export function PresentationDrawer({presentation}: {presentation:Presentation}) {
  return <div className="presentation">
    {presentation.pages.map((page,index)=><div key={index} className="presentation-page">
      <div className="page-number" aria-label={`Page ${index+1} of ${presentation.pages.length}`}>{index+1} / {presentation.pages.length}</div>
      <PageContent html={page.html}/>
    </div>)}
    {!presentation.pages.length && <p>No pages in this presentation.</p>}
  </div>
}
