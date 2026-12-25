"""Portable, offline HTML report. Drawings are generated from the IFC meshes."""

from collections import Counter
from html import escape as esc
from pathlib import Path

import numpy as np
from shapely.geometry import MultiPoint, box

LABELS = {
    "niche": "Niches",
    "access": "Approaches",
    "swing": "Doors",
    "front": "Cabinets",
    "height": "Heights",
    "wall": "Walls",
}


def svg_path(shape, cls):
    if shape is None or shape.is_empty:
        return ""

    def coords(g):
        if g.geom_type == "Polygon":
            for ring in [g.exterior, *g.interiors]:
                yield "M" + " ".join(f"{x:.2f},{-y:.2f}" for x, y in ring.coords) + "Z"
        elif hasattr(g, "geoms"):
            for item in g.geoms:
                yield from coords(item)

    return (
        '<path class="' + cls + '" d="' + "".join(coords(shape.simplify(1.6))) + '"/>'
    )


def level_detail(note, data):
    if note.category != "niche" or not note.objects[0].opening:
        return ""
    from checker import cabinet

    cut = data[note.objects[0].opening]
    boxes = [o for o in note.objects[1:] if cabinet(o)]
    if not boxes:
        return ""
    top = max(o.hi[2] for o in boxes) - cut.lo[2]
    h = cut.hi[2] - cut.lo[2]
    if top <= h + 0.5:
        return ""
    delta = top - h
    return f"""<div class="detail"><b>Cabinet extends {delta:.0f} mm above the opening</b>
    <svg viewBox="0 0 310 94" role="img" aria-label="Elevations from the opening base">
    <path d="M5 8H100V59H5Z" fill="#284648"/>
    <path d="M65 27H170V90H65Z" fill="#97d7c6"/>
    <path d="M65 27H100V59H65Z" fill="#e36535"/>
    <path d="M100 59H192M170 27H192" stroke="#264446" stroke-dasharray="3 2"/>
    <g font-size="11" fill="#17393b"><text x="197" y="30">Unit {top:.0f}</text>
    <text x="197" y="62">Cut {h:.0f}</text></g></svg>
    Dimensions in mm from the opening base. Check headroom in section. Diagram is schematic.</div>"""


def diagram(note, data, cache):
    from checker import footprint, section

    objs = note.objects
    a = objs[0]
    shape = note.spot
    c = (
        np.array(shape.centroid.coords[0])
        if not shape.is_empty
        else (a.lo[:2] + a.hi[:2]) / 2
    )
    extra = note.extra
    fan = isinstance(extra, tuple)
    if fan:
        c = np.array(extra[0].centroid.coords[0])
        radius = max(np.ptp(np.array(extra[0].exterior.coords), axis=0))
        h = max(850, radius * 1.95)
    elif note.category == "niche":
        c = (a.lo[:2] + a.hi[:2]) / 2
        h = max(2000, max(a.hi[:2] - a.lo[:2]) * 1.5)
    elif note.category == "access":
        c = (c + (a.lo[:2] + a.hi[:2]) / 2) / 2
        h = 2100
    else:
        h = max(1500, min(3100, max(a.hi[:2] - a.lo[:2]) * 1.4))
    w = h * 1.5
    x, y = c
    bounds = box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    result = [
        f'<svg class="plan" role="img" aria-label="Plan detail" viewBox="{x - w / 2} {-y - h / 2} {w} {h}">'
    ]
    z = note.z if note.z is not None else a.lo[2] + min(1100, (a.hi[2] - a.lo[2]) / 2)
    for o in sorted(
        data.values(), key=lambda d: (d in objs, d.kind in ["Door", "Wall"])
    ):
        if o.kind in ["Opening", "Covering"]:
            continue
        if o not in objs and (o.lo[2] > z + 900 or o.hi[2] < z - 1500):
            continue
        if not bounds.intersects(box(*o.lo[:2], *o.hi[:2])):
            continue
        if o.kind in ["Wall", "Column"]:
            key = (o.id, round(z, 3))
            if key not in cache:
                cache[key] = section(o, z)
            poly = cache[key]
            style = "wall"
        else:
            if o in objs:
                poly = footprint(o)
            else:
                if o.id not in cache:
                    cache[o.id] = MultiPoint(o.vertices[:, :2]).convex_hull
                poly = cache[o.id]
            style = (
                "object" if o in objs else ("door" if o.kind == "Door" else "context")
            )
            if o is not a and o in objs:
                style = "second"
        result.append(svg_path(poly, style))
    if extra is not None:
        result.append(svg_path(extra[0] if fan else extra, "zone"))
    result.append(svg_path(shape, "mark"))
    if fan:
        u, v = extra[1]
        result.append(
            f'<circle cx="{u}" cy="{-v}" r="{h * 0.025}" fill="#17393b" stroke="white" stroke-width="{h * 0.008}"/>'
        )
    result.append("</svg>")
    return "".join(result)


def names(o):
    return (
        f'<div class="name"><b>{esc(o.Tag or "#" + str(o.id))}</b> {esc(o.Name)}</div>'
    )


def render(path, depth, out, data, skipped, result):
    d, f, hits, notes, niches, deferred = result
    count = Counter(n.category for n in notes)
    cache = {}
    controls = (
        '<button class="on" data-type="all">All · ' + str(len(notes)) + "</button>"
    )
    cards = []
    for category, label in LABELS.items():
        if not count[category]:
            continue
        controls += (
            f'<button data-type="{category}">{label} · {count[category]}</button>'
        )
        for note in notes:
            if note.category != category:
                continue
            objs = note.objects
            ids = ", ".join(o.Tag or "#" + str(o.id) for o in objs)
            level = objs[0].level or "No storey"
            if category == "wall":
                level = objs[1].level or level
            cards.append(f'''<article data-group="{category}"><div class="draw">{diagram(note, data, cache)}</div>
             <div class="info"><header>{len(cards) + 1:02d} &nbsp; / &nbsp; {label} &nbsp; · &nbsp; {esc(level)}</header>
             <h2>{esc(note.title)}</h2><p>{esc(note.text)}</p>{level_detail(note, data)}
             <div class="ids">ID &nbsp; <span>{esc(ids)}</span></div>
             <details><summary>Elements and IFC GlobalIds</summary>
             {"".join(names(o) + "<code>" + esc(o.GlobalId) + "</code>" for o in objs)}</details></div></article>''')
    summary = f"Doors · {d - len(niches)}    /    Possible niches · {len(niches)}    /    Furniture · {f}"
    if not d or not f:
        summary = "Insufficient geometry to check approaches"
    missing = "".join(names(o) + esc(msg) for o, msg in skipped)
    proxies = sum(o.kind == "BuildingElementProxy" for o in data.values())
    top = f"""<header class="brand">OPENBIM &nbsp; / &nbsp; INTERIOR CHECKER &nbsp; 0.3</header>
        <h1>{esc(Path(path).name)}</h1><p class="subtitle">{summary}</p>
        <div class="stats"><div><strong>{len(hits)}</strong>Approaches &lt; {depth:g} mm</div>
        <div><strong>{count["swing"] + count["front"]}</strong>Swing scenarios</div>
        <div><strong>{count["height"]}</strong>Low fixtures</div>
        <div><strong>{count["wall"]}</strong>Wall overlaps</div></div>
        <details class="guide"><summary>Reading the report · Skipped elements: {len(skipped)}</summary>
        <p>Orange marks the area to review. The dot shows a possible hinge. Surrounding objects are simplified. Walls appear in section and furniture is projected onto the plan.</p>
        <p>Approach depth: {depth:g} mm. Door elements: {d}. Likely niches are grouped separately based on names and cabinet coverage. Check the {len(deferred)} deferred furniture pairs. Intervening walls do not block approach checks.</p>
        <p>Each swing is a possible 90° sector. The opening width stands in for leaf width. Check hinge locations, hardware and actual operation in your model.</p>
        <p>Wall checks sample seven horizontal sections per candidate pair. Built-in elements can overlap intentionally. IfcBuildingElementProxy · {proxies}. Height checks flag selected fixture names when their top is below 500 mm relative to their storey.</p>
        <p>IDs are IFC tags, often Revit element IDs. A # denotes an IFC record number. This report does not determine code compliance.</p>{missing}</details>"""
    template = Path(__file__).with_name("template.html").read_text(encoding="utf8")
    out.write_text(
        template.replace("<!--CARDS-->", "".join(cards))
        .replace("<!--CONTROLS-->", controls)
        .replace("<!--TOP-->", top),
        encoding="utf8",
    )
