# Architecture and decisions

One Node.js process reviews one repository selected at launch. It resolves the Git root, builds the first snapshot, and serves the React application through the frontend handler supplied by the launcher. The browser connects to the same loopback host at `/rpc`. The repository can be a separate checkout from the tool.

| Component | Responsibility |
| --- | --- |
| [Repository reader](../server/repository.ts) | Run Git through Effect, enumerate paths, classify changes and obtain unified patches. |
| [Process and transport](../server/app.ts) | Own the repository root, cached snapshot, refresh loop, WebSocket connections and JSON-RPC dispatch. |
| [Shared interface](../api/contract.ts) | Define runtime schemas for entities, requests, successful responses, errors and notifications. Both endpoints import this module. Keep it browser-compatible. |
| [Review UI](../web/main.tsx) and [layout](../web/style.css) | Own connection lifecycle, selection, tree visibility, view mode, hunk navigation and comment drafts. |
| [Diff presentation](../web/hunks.ts) | Parse hunk headers into source coordinates and pair changed lines for display. |
| [Integration tests](../server/review.test.ts) | Exercise repository fixtures, line pairing and a running server with a WebSocket client. |

## Decisions to preserve or deliberately revise

**Git owns review semantics.** Compare HEAD with the resulting working tree so staged and unstaged edits appear in a single review. Use the empty tree before the first commit. Git supplies ignore handling, rename detection and patches. A browser sends a repository-relative display path when commenting. The process chooses the repository root at startup.

**One bidirectional connection carries review state.** A filesystem edit can originate outside the browser. The browser requests the cached snapshot on connection and again after reconnecting. The server serially polls Git while clients are connected and broadcasts a replacement snapshot when its content changes. This lets a reconnecting client use the same initialization path without replaying missed events. Full snapshots include changed patches, so scan cost and message size grow with the worktree. Polling cadence is an implementation choice.

**Presentation shares one coordinate model.** Parse each hunk once into old and new line numbers. A deletion advances the old counter, an addition advances the new counter, and context advances both. Split view pairs rows for alignment. Padding has no source coordinate. Inline view consumes the same source lines. Keep panel width, row position and hunk index out of comment identity.

**Inline comments share the file mailbox.** The server keeps the source anchor with each comment and projects separate chat and comment transcripts. Reply notifications use the corresponding channel. Reopening a line shows that anchor’s replies.

The browser owns the [selection fragment](../specs/review.md#selection-links). Resolve links against source coordinates in the latest snapshot so a change of diff layout preserves their meaning. The fragment never enters the WebSocket protocol.

The [presentation upload handler](../server/presentation.ts) validates a raw TOML document against the shared Zod contract before publishing it. The process retains the latest accepted pages and sends them over the review socket on upload and connection. The [presentation drawer](../web/PresentationDrawer.tsx) sanitizes page HTML, renders embedded Mermaid diagrams on demand and uses the existing selection fragment for code links.

The shared review drawer owns the tab controls and panels for Files, Presentation and the Chat panel. The review UI keeps tab choice and drawer visibility separate from the selected source range. All three panels stay mounted while switching tabs so the tree and presentation keep their local state.

The [chat mailbox](../server/chat.ts) allocates a private temporary directory per server run and tracks outstanding timestamped messages. The browser opens a chat session on every connection. The server polls for matching reply files and pushes transcript updates to that session. The [Chat panel](../web/ChatPanel.tsx) displays the user message as plain text and passes reply HTML to the presentation page renderer.

Development starts through `server/dev.ts`, which supplies Vite middleware. The release starts through `server/main.js`, compiled from `server/main.ts`, which serves the packaged public directory. Both delegate API routing and repository state to `server/app.ts`. Keep Node runtime dependencies in the source manifest's dependencies and browser or build tooling in devDependencies. The build derives the distribution manifest from this split. The source checkout uses its lockfile for development, and release installations resolve the runtime manifest’s dependency ranges.
