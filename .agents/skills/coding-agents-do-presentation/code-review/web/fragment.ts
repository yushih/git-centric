import type { Anchor } from "../api/contract"

export type CodeRange = Anchor & { endLine?: number, col?: number, endCol?: number }
export type Address = { path: string, range?: CodeRange }

export function formatFragment({path, range}: Address) {
  const params = new URLSearchParams({file: path})
  if (range) {
    params.set("side", range.side)
    params.set("line", String(range.line))
    for (const key of ["endLine", "col", "endCol"] as const) {
      if (range[key] !== undefined) params.set(key, String(range[key]))
    }
  }
  return "#" + params
}

export function parseFragment(hash: string): Address | undefined {
  const params = new URLSearchParams(hash.replace(/^#/, ""))
  const path = params.get("file")
  if (!path || [...params.keys()].some(key => params.getAll(key).length !== 1)) return
  if (params.size === 1) return {path}
  const side = params.get("side")
  if (side !== "old" && side !== "new") return
  const numbers: Partial<Record<"line"|"endLine"|"col"|"endCol", number>> = {}
  for (const key of ["line","endLine","col","endCol"] as const) {
    const raw = params.get(key)
    if (raw === null) continue
    if (!/^[1-9]\d*$/.test(raw) || !Number.isSafeInteger(Number(raw))) return
    numbers[key] = Number(raw)
  }
  const {line, endLine = line, col = 1, endCol} = numbers
  if (!line || !endLine || endLine < line || (line === endLine && endCol !== undefined && endCol <= col)) return
  return {path, range: {path, side, ...numbers, line}}
}

// DOM Range offsets are UTF-16 boundaries. Measure only the source text,
// excluding the gutter, diff sign, and the opposite pane.
function endpoint(node: Node, offset: number) {
  const element = node instanceof Element ? node : node.parentElement
  const code = element?.closest("code[data-side]")
  if (!(code instanceof HTMLElement)) return
  const prefix = document.createRange()
  prefix.selectNodeContents(code)
  prefix.setEnd(node, offset)
  return {code, offset: prefix.toString().length}
}

export function readTextSelection(path: string, selection: Selection): CodeRange | undefined {
  if (selection.isCollapsed || !selection.rangeCount) return
  const dom = selection.getRangeAt(0)
  const start = endpoint(dom.startContainer, dom.startOffset)
  const end = endpoint(dom.endContainer, dom.endOffset)
  if (!start || !end) return
  const side = ([start.code.dataset.side, "old", "new"] as const).find(
    candidate => candidate && start.code.dataset[candidate] && end.code.dataset[candidate]
  )
  if (side !== "old" && side !== "new") return
  const line = Number(start.code.dataset[side])
  const last = Number(end.code.dataset[side])
  return {path, side, line, ...(last !== line && {endLine:last}), col:start.offset+1, endCol:end.offset+1}
}
