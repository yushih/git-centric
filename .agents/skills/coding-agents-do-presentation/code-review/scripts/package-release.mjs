import { mkdir, readFile, rm, writeFile } from "node:fs/promises"

// Start each release with a clean output tree, including the compiled server.
await rm("dist",{recursive:true,force:true})
await mkdir("dist")

const {version, repository, name,type,engines,dependencies, bin} = JSON.parse(await readFile("package.json","utf8"))
const manifest = {name,version,repository,type,engines,dependencies, bin}
await writeFile("dist/package.json",JSON.stringify(manifest,null,2)+"\n")

