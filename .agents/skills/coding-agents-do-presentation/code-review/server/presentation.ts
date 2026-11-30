import type { IncomingMessage, ServerResponse } from "node:http"
import { parse } from "smol-toml"
import { PresentationUpload, type Presentation } from "../api/contract.js"

export async function receivePresentation(
  request: IncomingMessage, response: ServerResponse, origin: string,
  publish: (presentation: Presentation) => void
) {
  function reject(status: number, message: string) {
    response.writeHead(status, {"Content-Type":"text/plain; charset=utf-8"}).end(message)
  }
  if (request.headers.host !== new URL(origin).host || (request.headers.origin && request.headers.origin !== origin))
    return reject(403, "Use the local review server.")
  if (request.method !== PresentationUpload.method) {
    response.setHeader("Allow", PresentationUpload.method)
    return reject(405, "Use POST.")
  }
  if (request.headers["content-type"]?.split(";")[0].trim() !== PresentationUpload.contentType)
    return reject(415, "Send an application/toml body.")
  const chunks: Buffer[] = []
  let bytes = 0
  try {
    for await (const chunk of request) {
      bytes += chunk.length
      if (bytes > 4 * 1024 * 1024) return reject(413, "Presentation exceeds 4 MiB.")
      chunks.push(chunk)
    }
    const source = new TextDecoder("utf-8", {fatal:true}).decode(Buffer.concat(chunks))
    const result = PresentationUpload.document.safeParse(parse(source))
    if (!result.success) return reject(400, "Expected a pages array with an html string for each page.")
    publish(result.data)
    response.writeHead(204).end()
  } catch {
    reject(400, "Could not read a UTF-8 TOML presentation.")
  }
}
