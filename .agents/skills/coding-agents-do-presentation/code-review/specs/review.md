# Working tree review
Compare the final worktree with HEAD (empty tree before the first commit). Include tracked paths and visible untracked paths. Keep deleted paths selectable. Display Git-detected renames with both names. Ignore rules apply to untracked files.
 
A local server owns one repository. Browsers request a snapshot over WebSocket and receive replacement snapshots when its contents change. Comments carry the displayed path, side, one-based line and text. An accepted comment is written to the temporary mailbox.

At desktop width start in split view with the explorer visible. Below 760px start inline with the explorer hidden. Allow manual overrides. Previous and next step through diff hunks across files. Every displayed source line accepts a comment.

## Acceptance scenarios

| Scenario | Observable outcome |
| --- | --- |
| Inventory | A clean tracked file remains selectable. A visible untracked file appears as added. An ignored untracked file is absent. |
| Review baseline | A staged edit followed by an unstaged edit shows the final content against HEAD. Before the first commit, new files appear as additions. |
| Moves and removals | A Git-detected rename appears at its destination with the source path available. A deleted file still exposes its old lines. |
| External edit | With a browser connected, editing a file on disk updates the review without a browser action. Reconnecting loads a snapshot and resumes updates. |
| Comment delivery | Submitting nonblank text sends the displayed repository-relative path, side, one-based source line and content. The server acknowledges receipt. |

## Browser acceptance

Use a checkout with multiple changed files, at least two hunks, and a replacement whose old and new line numbers differ.

- Open at desktop width. The explorer starts visible and split view uses the available main pane. Hide the explorer and verify the diff expands.
- Open below 760px. The explorer starts hidden and the diff starts inline. Open the tree, select a file, then switch modes. The same file remains selected.
- Step forward and backward across hunks and a file boundary. The destination hunk comes into view and navigation stops at the ends.
- Select a deleted line on the left and an added line on the right. Check the side and source number in each comment form. Alignment padding has no comment action. In inline view, a deletion still addresses its old line.
- Use the keyboard to select a line and submit a comment. Check the acknowledgment. Edit the selected file externally and observe the updated diff.

The integration suite covers inventory, a first commit baseline, rename and deletion, a paired line, a socket acknowledgment and an unsolicited update. The browser scenarios are manual checks.

## Selection links

The hash is a URLSearchParams query. The file is the repository-relative display path (destination for a rename). A file-only link opens the file. A code link also supplies `side=old|new` and `line`. Optional `endLine` defaults to the start line. Lines are one-based and inclusive. Columns are one-based UTF-16 cursor positions, matching browser text offsets. Selection starts at `col` and stops immediately before `endCol`. Omitting either column extends that boundary to the beginning or end of its line.

| Selection in src/app.ts | Fragment |
| --- | --- |
| Old line 8 | `#file=src%2Fapp.ts&side=old&line=8` |
| New lines 8 through 12 | `#file=src%2Fapp.ts&side=new&line=8&endLine=12` |
| Characters 3 through 6 on line 8 | `#file=src%2Fapp.ts&side=new&line=8&col=3&endCol=7` |
| Line 8 column 3 through the first six characters of line 12 | `#file=src%2Fapp.ts&side=new&line=8&endLine=12&col=3&endCol=7` |

Opening a link or using browser history restores the file and highlights the displayed source range on its specified side. Scroll to its start when the snapshot arrives. A click selects a whole line and opens its comment form. Selecting text on one side writes the normalized range, including backward drags. Inline context can represent either side. A linked selection opens without a comment form. Links address the current diff, so unavailable files or endpoints have a visible status. A link carries no repository identity or historical revision.

## Presentation acceptance

Upload a TOML presentation as described in [the presentation design](../PRESENTATION_DESIGN.md). Connected reviewers see the ordered pages and new connections receive the latest accepted presentation. Reject an invalid upload without replacing the current pages. Reloading the server starts a fresh session.

With a presentation loaded, verify that the left drawer opens by default, has a numbered separator above each page and scrolls independently. Toggle it and check that the review pane uses the freed space. A page can contain formatted HTML, Mermaid diagrams and selection links. Follow a link and verify the corresponding source highlight in the review pane.

## Shared review drawer

Files, Presentation and Chat share one collapsible left drawer. Switching tabs or reopening the drawer preserves the current diff selection. Open Files initially unless a presentation arrives before the reviewer chooses a drawer view. Presentation supports the existing code links and diagram rendering. Chat keeps its composer at the bottom while the transcript scrolls. Verify tab switching with the pointer and arrow keys at desktop and mobile widths.

## File-backed chat

Sending nonblank text writes its exact UTF-8 contents to a timestamp-named file in the temporary chat directory printed at server startup. A responder publishes HTML beside it as `<timestamp>.reply`. The originating chat receives the reply under its matching message, including when replies arrive out of order. A live tab recovers its transcript after a socket reconnect. Replies support the same sanitized HTML, Mermaid blocks and code links as presentation pages.

## Inline comment replies

An inline comment uses the timestamped chat mailbox. Its file starts with the repository-relative path, side, one-based source line number and the first 1,000 Unicode code points of the displayed source line, followed by the comment. Keep the composer open on send. Display waiting comments and their rendered HTML replies below that line's input. Switching between paths, sides, lines or the drawer chat must keep each conversation separate, including after a WebSocket reconnect.

## Distribution acceptance

The development launcher serves the frontend with Vite. A release directory can be copied away from the checkout, installed from its runtime manifest with `npm install --omit=dev --package-lock=false`, and started with plain Node and Git. The release omits `package-lock.json`. It includes compiled browser assets and executable JavaScript for the server and shared contract. Both launchers expose the same repository, WebSocket and presentation endpoints.
