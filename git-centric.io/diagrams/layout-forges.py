"""Apply the site's symmetric two-row layout after exporting the Mermaid SVG."""

import argparse
from pathlib import Path
from xml.dom import minidom

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("diagram", nargs="?", default="multiple-forges",
                    choices=("multiple-forges", "single-forge"))
diagram = parser.parse_args().diagram
asset = Path(__file__).resolve().parents[2] / "docs/assets" / f"{diagram}.svg"
document = minidom.parse(str(asset))
svg = document.documentElement
svg.setAttribute("viewBox", "0 0 640 360")
svg.setAttribute("style", "max-width: 640px;")

# The repository pair and the forge trio share a midpoint at x=320.
positions = {
    "a": (96, 40), "b": (320, 40), "c": (544, 40),
    "dev1": (180, 320), "dev2": (460, 320), "more": (590, 320),
}
groups = svg.getElementsByTagName("g")
labels = [g for g in groups if g.getAttribute("class") == "edgeLabel"]
for g in groups:
    if "node" in g.getAttribute("class").split():
        name = g.getAttribute("id").split("-")[-2]
        x, y = positions[name]
        g.setAttribute("transform", f"translate({x},{y})")

# Mermaid emits edge labels in edge order. Fan the attachment points apart
# and place labels near the forge ends, clear of the crossings and divider.
edges = [p for p in svg.getElementsByTagName("path") if p.hasAttribute("data-edge")]
for edge, label in zip(edges, labels, strict=True):
    _, forge, repo, _ = edge.getAttribute("id").split("_")
    if repo == "more":
        continue
    x1 = positions[forge][0] + (-30 if repo == "dev1" else 30)
    x2 = positions[repo][0] + {"a": -38, "b": 0, "c": 38}[forge]
    edge.setAttribute("d", f"M{x1},70 L{x2},290")
    label.setAttribute("transform", f"translate({x1 * .8 + x2 * .2:.1f},114)")

parent = edges[0].parentNode
for old in list(parent.getElementsByTagName("line")):
    if old.getAttribute("id") == "tier-divider":
        parent.removeChild(old)
divider = document.createElementNS(svg.namespaceURI, "line")
for key, value in {"id": "tier-divider", "x1": "20", "x2": "620", "y1": "180",
                   "y2": "180", "stroke": "#82798e", "stroke-width": "2",
                   "stroke-linecap": "round", "stroke-dasharray": "1 7"}.items():
    divider.setAttribute(key, value)
parent.insertBefore(divider, edges[0])
if diagram == "single-forge":
    # Keep the forge on the same centerline as slide one. Reserve the space
    # to its right for the annotation, outside the sync paths.
    for old in list(svg.getElementsByTagName("text")):
        if old.getAttribute("id") == "failure-callout":
            old.parentNode.removeChild(old)
    callout = document.createElementNS(svg.namespaceURI, "text")
    for key, value in {"id": "failure-callout", "x": "392", "y": "45",
                       "style": "fill:#ab202d;font:15px monospace"}.items():
        callout.setAttribute(key, value)
    callout.appendChild(document.createTextNode("→ single point of failure"))
    svg.appendChild(callout)

asset.write_text(svg.toxml() + "\n")
