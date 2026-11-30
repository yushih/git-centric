# Agent Symposium

A local review tool for uncommitted Git changes. Use Node.js 22.12 or newer and Git.

```sh
npm ci
npm run dev -- /absolute/path/to/repository
```

Open http://127.0.0.1:5173. Set PORT to choose another port. The server resolves the repository root from the supplied directory. Omitting the argument reviews the current directory.

Select a file in the explorer. Previous diff and Next diff navigate hunks across files. Select a line to send its path, revision side, line number and comment. The server writes the location, source excerpt and comment to the chat mailbox. Publish a matching .reply file to display the response below that line’s comment input.

## Specification-driven development

Start with the [repository guide for agents and contributors](AGENTS.md). It identifies the source of truth for each kind of change and the checks to run before handoff. The [review specification](specs/review.md) defines acceptance scenarios. The [architecture guide](docs/architecture.md) explains component ownership and design decisions. The [shared Zod contract](api/contract.ts) defines the wire interface.

Click a diff line or select source text to update the URL. Copy the address to reopen that selection in the same repository. See [selection link examples](specs/review.md#selection-links) for whole-line and column ranges.

## Presenting a review

Send a UTF-8 TOML file to the running server (4 MiB maximum).

```sh
curl --fail -H 'Content-Type: application/toml' --data-binary @presentation.toml http://127.0.0.1:5173/api/presentation
```

```toml
[[pages]]
html = '<h2>Review the change</h2><a href="#file=src%2Fapp.ts&side=new&line=8">Open line 8</a>'

[[pages]]
html = """<pre class="mermaid">flowchart LR
  Browser --> Server
</pre>"""
```

A successful upload returns HTTP 204 and replaces the presentation for connected reviewers. New tabs receive the latest presentation. It is held in memory until the server exits.

## Replying to a chat message

At startup the server prints `Chat directory: <path>`. Each submitted message appears there as a UTF-8 file named with a unique Unix timestamp in milliseconds. To reply, write an HTML snippet to a staging file, then rename it to `<timestamp>.reply` in that directory. The rename publishes the complete reply atomically. The server delivers the reply to the originating chat, which supports the same Mermaid blocks and selection links as a presentation page.

## Building and running a release

In the source checkout, run `npm ci` and `npm run build`. Distribute the entire generated `dist/` directory, including its runtime manifest and `public/` assets.

On the target machine, install Node.js 22.12 or newer and Git. From the copied release directory run:

```sh
npm install --omit=dev --package-lock=false
npm start -- /absolute/path/to/repository
```

The equivalent direct launch is `node server/main.js /absolute/path/to/repository`. The server locates the compiled frontend relative to its own JavaScript entry point. The repository argument and PORT setting work as in development.
