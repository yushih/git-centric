import { createServer as createVite } from "vite"
import { startServer } from "./app.js"

const vite = await createVite({server:{middlewareMode:true,hmr:false},appType:"spa"})
await startServer(vite.middlewares)
