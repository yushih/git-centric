# Scenario presentations

Keep existing scenario links. Each opens a deck with the architecture diagram
first and the scenario explanation next. Use native vertical scrolling and snap
positions for wheel and touch pagination, plus previous and next edge buttons.
Verify initial state, both input paths, end states and narrow layouts in Chrome.

Verified in headless Chrome with Node 26 running /tmp/gc-slide-check.cjs.
All three decks opened on slide one and passed forward/back arrow checks,
desktop wheel pagination and mobile-emulated touch pagination.

Revision: show one scenario at a time in the same page position. Its pages
replace each other in place. Center the controls across the two side borders.
Verify fragment navigation, gestures and button placement at both widths.

Reverified all three scenarios with /tmp/gc-slide-check.cjs in headless Chrome
at 1280px and 360px. Each selection showed one deck and one slide. Both arrow
centers aligned with their frame borders within one CSS pixel. Button, wheel,
and emulated touch navigation passed.

Clarification: render all three decks on the page simultaneously. Scenario
links jump to their decks. Within each deck, show one slide at a time.
Verified the clarified layout at 360px and 1280px with /tmp/gc-slide-check.cjs.
All three decks remained visible after each scenario selection. In-place
pagination, edge controls, mouse wheel and emulated touch checks passed.
