"""Lay out the cyclic IPFS topology after Mermaid exports its nodes and markers."""

from pathlib import Path
from xml.dom import minidom

asset = Path(__file__).resolve().parents[2] / "docs/assets/ipfs-structure.svg"
svg = minidom.parseString(asset.read_text().replace("<br>", "<br/>")).documentElement
svg.setAttribute("viewBox", "0 0 948 464")
svg.setAttribute("style", "max-width:948px")
positions = {"name": (150, 224), "cloud": (785, 224), "index": (526, 224)}
routes = {
    "daemonA_name": ("M150,92 V198", (150, 150)),
    "daemonB_name": ("M150,371 V250", (150, 305)),
    "kuboA_cloud": ("M750,88 V148", (750, 125)),
    "kuboB_cloud": ("M750,375 V298", (750, 321)),
    "name_index": ("M247,224 H415", (333, 207)),
    "cidA": ("M614,248 L687,214", None),
    "cidB": ("M614,248 L687,253", None),
}
# Mirror the peer rows across the shared services. Kubo and its daemon
# counterpart occupy separate columns so their external links never cross.
for peer, y in (("A", 66), ("B", 397)):
    for component, x in (("daemon", 150), ("repo", 450), ("kubo", 750)):
        positions[component + peer] = (x, y)
    # Route each pull along the outer edge of its peer, away from shared services.
    outward = -1 if peer == "A" else 1
    pull_y = y + outward * 39
    routes[f"kubo{peer}_daemon{peer}"] = (
        f"M750,{y + outward * 22} V{pull_y} H150 V{y + outward * 26}", (450, pull_y)
    )
    routes[f"daemon{peer}_repo{peer}"] = (f"M257,{y} H391", None)
    routes[f"repo{peer}_kubo{peer}"] = (f"M509,{y} H711", None)

def draw_cloud(group):
    """Use the Mermaid label lines for the title and the two enclosed repo boxes."""
    label = group.getElementsByTagName("p")[0]
    title, *repos = [node.data for node in label.childNodes if node.nodeType == node.TEXT_NODE]
    # Retain Mermaid's label as the editable content for repeat exports.
    group.getElementsByTagName("path")[0].setAttribute("display", "none")
    label_group = next(g for g in group.getElementsByTagName("g")
                       if g.getAttribute("class") == "label")
    label_group.setAttribute("display", "none")
    for old in list(group.getElementsByTagName("g")):
        if old.getAttribute("id") == "cloud-contents":
            group.removeChild(old)
    contents = svg.ownerDocument.createElementNS(svg.namespaceURI, "g")
    contents.setAttribute("id", "cloud-contents")
    group.appendChild(contents)

    def add(tag, attributes, text=None):
        element = svg.ownerDocument.createElementNS(svg.namespaceURI, tag)
        for key, value in attributes.items():
            element.setAttribute(key, str(value))
        if text:
            element.appendChild(svg.ownerDocument.createTextNode(text))
        contents.appendChild(element)

    add("path", {"d": "M-130,0 Q-143,-29 -111,-43 Q-110,-69 -76,-63 "
                      "Q-53,-86 -30,-70 Q0,-89 31,-70 Q64,-83 83,-57 "
                      "Q119,-63 120,-31 Q148,-12 127,15 Q142,45 111,50 "
                      "Q99,76 67,65 Q44,83 19,69 Q-12,85 -35,69 "
                      "Q-69,83 -86,60 Q-121,62 -121,35 Q-145,21 -130,0 Z",
                 "fill": "#e9e3ff", "stroke": "#5437aa", "stroke-width": 2})
    text_style = {"text-anchor": "middle", "font-family": "monospace",
                  "font-size": 16, "fill": "#201e29", "x": 0}
    add("text", {**text_style, "y": -37, "font-weight": "bold"}, title)
    for row, repo in enumerate(repos):
        y = -26 + row * 39
        add("rect", {"x": -94, "y": y, "width": 188, "height": 32,
                     "style": "fill:#faf9f6;stroke:#5437aa;stroke-width:2;"
                              "stroke-linecap:round;stroke-dasharray:1 5"})
        add("text", {**text_style, "y": y + 22}, repo)


for group in svg.getElementsByTagName("g"):
    kind = group.getAttribute("class").split()
    if "node" in kind:
        name = group.getAttribute("id").split("-")[-2]
        x, y = positions[name]
        group.setAttribute("transform", f"translate({x},{y})")
        if name == "cloud":
            draw_cloud(group)
    elif "cluster" in kind:
        top = 10 if group.getAttribute("id").endswith("peerA") else 341
        box = group.getElementsByTagName("rect")[0]
        for key, value in {"x": 15, "y": top, "width": 870, "height": 92 if top == 10 else 114}.items():
            box.setAttribute(key, str(value))
        title = group.getElementsByTagName("g")[0]
        title.setAttribute("transform", f"translate(32,{top + 4})")
    elif "edgeLabel" in kind:
        edge_id = group.getElementsByTagName("g")[0].getAttribute("data-id")
        label = routes[edge_id[2:-2] if edge_id.startswith("L_") else edge_id][1]
        if label:
            group.setAttribute("transform", f"translate({label[0]},{label[1]})")

for edge in svg.getElementsByTagName("path"):
    if not edge.hasAttribute("data-edge"):
        continue
    edge_id = edge.getAttribute("data-id")
    name = edge_id[2:-2] if edge_id.startswith("L_") else edge_id
    edge.setAttribute("d", routes[name][0])
    if name in ("cidA", "cidB"):
        # These links meet the inner repo boxes. Paint them over the index
        # and cloud fills so both branches stay visible across the boundaries.
        edge.setAttribute("style", "fill:none;stroke:#5437aa;stroke-dasharray:2 5;stroke-linecap:round")
        svg.appendChild(edge)
asset.write_text(svg.toxml() + "\n")
