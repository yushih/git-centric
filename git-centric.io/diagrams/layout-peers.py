"""Position the Mermaid peer mesh after SVG export, retaining its labels and markers."""

from math import hypot
from pathlib import Path
from xml.dom import minidom

asset = Path(__file__).resolve().parents[2] / "docs/assets/developer-peers.svg"
svg = minidom.parse(str(asset)).documentElement
centers = {
    "a": (126, 54),
    "b": (474, 54),
    "c": (126, 402),
    "d": (474, 402),
}
svg.setAttribute("viewBox", "0 0 600 456")
svg.setAttribute("style", "max-width: 600px;")
sizes = {}
labels = {}
for group in svg.getElementsByTagName("g"):
    kind = group.getAttribute("class").split()
    if "node" in kind:
        name = group.getAttribute("id").split("-")[-2]
        x, y = centers[name]
        group.setAttribute("transform", f"translate({x},{y})")
        box = group.getElementsByTagName("rect")[0]
        sizes[name] = [float(box.getAttribute(key)) / 2 for key in ("width", "height")]
    elif "cluster" in kind:
        box = group.getElementsByTagName("rect")[0]
        box.setAttribute("width", "584")
        box.setAttribute("height", "440")
        box.setAttribute("stroke-linecap", "round")
    elif "edgeLabel" in kind:
        edge_id = group.getElementsByTagName("g")[0].getAttribute("data-id")
        labels[edge_id] = group


def endpoint(source, target):
    """Clip the center-to-center segment to the box, allowing for its arrowhead."""
    x, y = centers[source]
    dx, dy = centers[target][0] - x, centers[target][1] - y
    w, h = sizes[source]
    fraction = 1 / max(abs(dx) / w, abs(dy) / h) + 4 / hypot(dx, dy)
    return x + dx * fraction, y + dy * fraction


for edge in svg.getElementsByTagName("path"):
    if not edge.hasAttribute("data-edge"):
        continue
    edge_id = edge.getAttribute("id").split("L_")[-1]
    a, b, _ = edge_id.split("_")
    x1, y1 = endpoint(a, b)
    x2, y2 = endpoint(b, a)
    edge.setAttribute("d", f"M{x1},{y1} L{x2},{y2}")
    # Place both diagonal labels toward their upper corners, away from the crossing.
    fraction = 0.3 if x1 != x2 and y1 != y2 else 0.5
    x = x1 + fraction * (x2 - x1)
    y = y1 + fraction * (y2 - y1)
    labels["L_" + edge_id].setAttribute(
        "transform", f"translate({x},{y})"
    )
asset.write_text(svg.toxml() + "\n")
