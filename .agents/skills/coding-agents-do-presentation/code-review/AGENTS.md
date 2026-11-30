# Worktree Review contributor guide

This guide applies throughout the repository. Worktree Review helps a developer inspect uncommitted Git changes in one local checkout and attach feedback to an exact line. The first release covers read-only review and comment acknowledgment. Treat persistence, repository editing, and remote hosting as product scope changes.

## Start here

| Question | Source of truth |
| --- | --- |
| What must a reviewer be able to do? | [Review specification and acceptance scenarios](specs/review.md) |
| Which component owns a change, and why? | [Architecture and decisions](docs/architecture.md) |
| Which messages can cross the socket? | [Shared Zod contract](api/contract.ts) |
| How do I launch the project? | [README](README.md) |

## Change workflow

1. Identify the affected acceptance scenario. For new behavior, write the observable outcome in the specification first. For a bug fix, use the existing scenario and capture the failing case.
2. Map the change to its owning component. When changing an architectural decision, update its rationale and consequences in the architecture guide in the same change. Internal refactors can reuse the existing specification.
3. For a wire change, edit the shared Zod schemas first. Carry the change through the sender, receiver, validation and transport tests. Account for clients already connected during a refresh or reconnect.
4. Implement and verify the outcome through the normal entry point. In the handoff, identify the scenario exercised, checks run, and any remaining verification gap. Update launch instructions if a command or prerequisite changes.

## Implementation conventions

- Use strict TypeScript, ES modules and descriptive names. Infer wire types from Zod. Keep untrusted data at the boundary until it has been validated.
- Express fallible repository I/O as Effects. Compose dependent steps with `Effect.gen` and run effects at the process boundary. Keep patch parsing, line pairing and tree construction pure.
- Pass Git paths as literal arguments to `execFile`. Preserve repository-relative paths and NUL-delimited filename handling. Keep Git processes and filesystem access in the backend.
- Keep server-owned review data separate from React interaction state. Preserve keyboard-operable controls, visible focus, accessible names, and status cues that also work without color.

## Quality checks

Use Node.js 22.12 or newer and Git. Install from the lockfile with `npm ci`. For executable changes run `npm test` and `npm run build`. The build checks strict TypeScript and produces the distributable Node application and compiled frontend. Integration tests use disposable Git repositories and a local WebSocket listener.

Match verification to the change. Exercise repository semantics against real Git, wire behavior across a socket, and coordinate math with old/new line assertions. For layout or interaction changes run the affected [browser scenarios](specs/review.md#browser-acceptance) at desktop and mobile widths. Record manual results separately from automated coverage. For documentation-only edits verify paths, commands and statements against their owners.
