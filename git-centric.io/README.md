# git-centric.io design system

The site resembles a printed network field guide. The opening wordmark is built
from seven rows of square cells inspired by the GitHub contribution calendar. Square corners and dashed paths
recall text-mode network maps. Keep the rest of the page quiet enough to read.

## Tokens and layout

The canonical CSS variables live in [site.css](../docs/site.css). Paper is
#faf9f6, ink #201e29, violet #5437aa, lilac #e9e3ff and rule #b8b3c2.
Use system sans for explanations and monospace for navigation, scenario names
and diagrams. Use a centered 72rem column and left-align content. Keep diagrams
centered. At small widths the scenario index and rationale list stack.

## Components

The page frame uses underlined, plain-text GC(1) marks at both header corners
and the lower right. Center the Source link in the header and keep the copyright
and Singapore credit at the lower left.

- Spell the banner wordmark “Git-centric”. Scale its vector grid proportionally.
  Place 10-unit cells on a 12-unit pitch. Use pale sage (#e0e8df) for empty
  cells and deep greens (#116530 through #238443) for letter strokes. Reserve
  this palette for the banner and give the image the accessible name “Git-centric”.
- Give each rationale a plus marker, a bold lead and one short explanation.
- Give each scenario a distinct text-mode topology icon and a descriptive
  native fragment link. Keep the same title at its destination.
- Keep Mermaid sources in diagrams/. Export SVGs to ../docs/assets/ under
  matching names with a transparent background, monospace labels, violet
  lines and lilac nodes. Keep edge labels short enough to read on a phone.
- Provide an informative image alternative and visible keyboard focus. Use
  native anchors so deep links and browser Back work offline.

## Adding slides

In docs/index.html, find the scenario by its ID. Append an article or figure
with class="slide" directly inside its .slides container. Keep the Mermaid
diagram first. For a text slide, wrap a short heading and paragraph in one div.
The edge arrows and page count update automatically.

All three scenario decks are visible on the page. Each deck’s slides share one
grid cell, sized by the tallest slide. Center each arrow across its side border
and leave half a button width of clearance outside the frame.

After exporting multiple-forges.svg with Mermaid, run
`python git-centric.io/diagrams/layout-forges.py` from the repository root.
It centers both rows, positions the sync labels, and draws the dotted divider.
For the single-forge comparison, pass `single-forge` to the same script to add its red failure callout.
After exporting developer-peers.svg, run `python git-centric.io/diagrams/layout-peers.py`
to place the four repos at the corners of a square.
After exporting ipfs-structure.svg, run `python git-centric.io/diagrams/layout-ipfs.py`
to align IPNS and IPFS side by side and connect the CIDs field to the cloud.
