# Project website

Build a static introduction in docs/ and record its visual system in git-centric.io/.
Visitors see the project banner, read the design rationales, then choose among
three deployment models. Each native fragment opens a titled section with a
Mermaid architecture diagram and a short explanation based on the root README.

Implement the visual tokens, banner, scenario navigation and diagrams. Verify
all fragment targets, offline assets and narrow-screen layout in a browser.

Verified on 2026-11-30 with headless Chrome from the repository root.
Running `node /tmp/gc-site-check.cjs` with Node 26 verified local image
loading, zero horizontal overflow, and navigation into and back from each
scenario at 320, 768 and 1440 CSS pixels with JavaScript disabled.
