import React from "react"
import type { Presentation } from "../api/contract"
import { PresentationDrawer } from "./PresentationDrawer"

const tabs = ["Files", "Presentation", "Chat"] as const
export type DrawerTab = typeof tabs[number]

type Props = {
  open: boolean
  active: DrawerTab
  select: (tab: DrawerTab) => void
  presentation?: Presentation
  chat: React.ReactNode
  children: React.ReactNode
}

export function ReviewDrawer({open, active, select, presentation, chat, children}: Props) {
  const panels = [
    children,
    presentation ? <PresentationDrawer presentation={presentation}/> : <p>No presentation loaded.</p>,
    chat
  ]
  return <aside id="review-drawer" aria-label="Review drawer" hidden={!open}>
    <div role="tablist" aria-label="Review tools" className="drawer-tabs">
      {tabs.map((tab, index)=><button key={tab} id={'drawer-tab-'+index} role="tab"
        aria-selected={active===tab} aria-controls={'drawer-panel-'+index} tabIndex={active===tab?0:-1}
        onClick={()=>select(tab)} onKeyDown={event=>{
          const destinations: Record<string,number> = {
            ArrowLeft:(index+tabs.length-1)%tabs.length, ArrowRight:(index+1)%tabs.length,
            Home:0, End:tabs.length-1
          }
          const next=destinations[event.key]
          if(next===undefined)return
          event.preventDefault()
          select(tabs[next])
          document.getElementById('drawer-tab-'+next)?.focus()
        }}>{tab}</button>)}
    </div>
    {tabs.map((tab,index)=><div key={tab} role="tabpanel" tabIndex={0} id={'drawer-panel-'+index}
      aria-labelledby={'drawer-tab-'+index} hidden={active!==tab} className="drawer-panel">{panels[index]}</div>)}
  </aside>
}
