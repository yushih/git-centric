#!/usr/bin/env node
import { createReadStream } from "node:fs"
import { stat } from "node:fs/promises"
import { extname, join } from "node:path"
import { fileURLToPath } from "node:url"
import { startServer } from "./app.js"

const publicDir = fileURLToPath(new URL("../public/", import.meta.url))
const contentTypes: Record<string,string> = {
  ".html":"text/html; charset=utf-8", ".js":"text/javascript; charset=utf-8",
  ".css":"text/css; charset=utf-8", ".svg":"image/svg+xml", ".png":"image/png",
  ".woff2":"font/woff2", ".woff":"font/woff", ".json":"application/json"
}

await startServer(async (request,response)=>{
  if (request.method !== "GET" && request.method !== "HEAD") {
    response.writeHead(405,{Allow:"GET, HEAD"}).end()
    return
  }
  let path: string
  try {
    path = decodeURIComponent((request.url ?? "/").split("?")[0])
  } catch {
    response.writeHead(400).end()
    return
  }
  const parts = path === "/" ? ["index.html"] : path.slice(1).split("/")
  if (parts.some(part=>!part || part.startsWith(".") || /[\\:\0]/.test(part))) {
    response.writeHead(404).end()
    return
  }
  const file = join(publicDir,...parts)
  try {
    const info = await stat(file)
    if (!info.isFile()) {response.writeHead(404).end();return}
    response.writeHead(200,{
      "Content-Type":contentTypes[extname(file)] ?? "application/octet-stream",
      "Content-Length":info.size,
      "X-Content-Type-Options":"nosniff"
    })
    if (request.method === "HEAD") response.end()
    else createReadStream(file).on("error",()=>response.destroy()).pipe(response)
  } catch {
    response.writeHead(404).end()
  }
})
