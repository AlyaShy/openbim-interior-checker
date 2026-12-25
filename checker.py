"""OpenBIM Interior Checker 0.3. All working coordinates in millimetres."""

import math
import re
import sys
import webbrowser
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely as S
from shapely.geometry import Polygon, box

from model import load

EPS = 1e-5


def clip(poly, axis, bound, sign):
    """Sutherland-Hodgman half-space clipping in the door's frame."""
    result = []
    a = poly[-1]
    da = sign * (a[axis] - bound)
    for b in poly:
        db = sign * (b[axis] - bound)
        if (da < 0) != (db < 0):
            result.append(a + (b - a) * (da / (da - db)))
        if db >= 0:
            result.append(b)
        a, da = b, db
    return result


def nearest(points, faces, lo, hi, depth):
    """Clip mesh faces to door width and height before measuring distance."""
    low, high = points.min(axis=0), points.max(axis=0)
    overlap = np.minimum(high, hi) - np.maximum(low, lo)
    if min(overlap[0], overlap[2]) < 1 - EPS:
        return None
    triangles = points[faces]
    bottom, top = triangles.min(axis=1), triangles.max(axis=1)
    margin = np.array([0, depth, 0])
    candidates = ((top >= lo - margin) & (bottom <= hi + margin)).all(axis=1)
    best = None
    for tri in triangles[candidates]:
        poly = tri
        for axis in (0, 2):
            poly = clip(poly, axis, lo[axis], 1)
            if poly:
                poly = clip(poly, axis, hi[axis], -1)
            if not poly:
                break
        if not len(poly):
            continue
        ymin = min(v[1] for v in poly)
        ymax = max(v[1] for v in poly)
        if ymax < lo[1] - EPS:
            side, gap = "−Y", lo[1] - ymax
        elif ymin > hi[1] + EPS:
            side, gap = "+Y", ymin - hi[1]
        else:
            return "Opening", 0.0
        if gap < depth - EPS and (best is None or gap < best[1]):
            best = side, float(gap)
    # A large closed solid can surround the entire check box. In that case
    # no face needs to cross it. Test containment by signed solid angle.
    if (low <= lo).all() and (high >= hi).all():
        rays = triangles - (lo + hi) / 2
        norm = np.linalg.norm(rays, axis=2, keepdims=True)
        a, b, c = (rays / np.maximum(norm, EPS)).transpose(1, 0, 2)
        numerator = (a * np.cross(b, c)).sum(axis=1)
        denominator = 1 + (a * b + b * c + c * a).sum(axis=1)
        if abs(np.arctan2(numerator, denominator).sum()) > np.pi:
            return "Opening", 0.0
    return best


@dataclass
class Note:
    category: str
    title: str
    text: str
    objects: list
    spot: object
    extra: object = None
    z: float | None = None


def section(o, z):
    """Build a horizontal section from segments of cut triangles, preserving holes."""
    tri = o.vertices[o.faces]
    tri = tri[(tri[:, :, 2].min(1) < z) & (tri[:, :, 2].max(1) > z)]
    if not len(tri):
        return Polygon()
    a, b = tri, tri[:, [1, 2, 0]]
    mask = (a[:, :, 2] < z) != (b[:, :, 2] < z)
    a, b = a[mask], b[mask]
    p = a + (b - a) * ((z - a[:, 2]) / (b[:, 2] - a[:, 2]))[:, None]
    return S.build_area(S.union_all(S.linestrings(p[:, :2].reshape(-1, 2, 2).round(3))))


def footprint(o):
    if not hasattr(o, "plan"):
        xy = o.vertices[o.faces, :2].round(3)
        a, b = xy[:, 1] - xy[:, 0], xy[:, 2] - xy[:, 0]
        xy = xy[abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) > 1.0e-6]
        o.plan = S.union_all(S.polygons(xy), grid_size=0.01) if len(xy) else Polygon()
    return o.plan


def near(a, b, dist=0):
    return min(a.hi[2], b.hi[2]) - max(a.lo[2], b.lo[2]) >= 1 - EPS and bool(
        (np.minimum(a.hi[:2], b.hi[:2]) + dist >= np.maximum(a.lo[:2], b.lo[:2])).all()
    )


def wall_test(o, wall):
    if not near(o, wall):
        return
    lower = np.maximum(o.lo, wall.lo)
    upper = np.minimum(o.hi, wall.hi)
    if min(upper - lower) < 1 - EPS:
        return
    best = 0
    result = None
    for part in [0.0061, 0.0371, 0.2371, 0.5043, 0.7691, 0.9653, 0.9931]:
        z = lower[2] + part * (upper[2] - lower[2])
        q = section(o, z).intersection(section(wall, z))
        if q.area >= 100 and q.area > best:
            result = (q, z)
            best = q.area
    return result


def sector(origin, u, n, width):
    """90 degree fan, from closed to perpendicular. No leaf thickness."""
    theta = np.linspace(0, math.pi / 2, 91)
    return Polygon(
        [origin, *[origin + width * (u * math.cos(t) + n * math.sin(t)) for t in theta]]
    )


def fan_hits(start, axis, normal, width, obstacle):
    for p, u, hinge in [(start, axis, "A"), (start + axis * width, -axis, "B")]:
        fan = sector(p, u, normal, width)
        q = fan.intersection(obstacle)
        if q.area >= 10:
            yield hinge, fan, q


def cabinet(o):
    return bool(re.search(r"\bpax\b|шкаф|armario|wardrobe|closet", o.Name, re.IGNORECASE))


def is_niche(door, span, blocks):
    if not re.search(r"про[её]м|opening|hueco|van[оo]|niche|ниша", door.Name, re.IGNORECASE):
        return False
    fill = [interval for obj, gap, interval in blocks if cabinet(obj) and gap < 50]
    if not fill:
        return False
    coverage = S.union_all([box(a, 0, b, 1) for a, b in fill]).area
    return coverage >= 0.75 * span


def check_doors(data, depth):
    furniture = [o for o in data.values() if o.kind == "FurnishingElement"]
    doors = [o for o in data.values() if o.kind == "Door"]
    notes = []
    hits = []
    niches = []
    deferred = []
    for door in doors:
        frame = data.get(door.opening, door)
        r = door.r
        t = frame.lo
        p = (frame.vertices - t) @ r
        lo, hi = p.min(0), p.max(0)
        width = hi[0] - lo[0]
        if width < 1:
            continue
        origin = "wall opening" if frame is not door else "door bounds"
        blocks = []
        checks = []
        for item in furniture:
            if not near(frame, item, max(depth, width)):
                continue
            local = (item.vertices - t) @ r
            match = nearest(local, item.faces, lo, hi, max(depth, width))
            if not match:
                continue
            side, gap = match
            a = max(lo[0], local[:, 0].min())
            b = min(hi[0], local[:, 0].max())
            blocks.append((item, gap, (a, b)))
            checks.append((item, side, gap, a, b))
        if is_niche(door, width, blocks):
            niches.append(door)
            deferred.extend(
                (door, i, side, gap)
                for i, side, gap, _, _ in checks
                if gap < depth - EPS
            )
            units = [i for i, g, _ in blocks if cabinet(i) and g < 50]
            notes.append(
                Note(
                    "niche",
                    "Possible niche · %.0f mm" % width,
                    "The name and cabinet coverage suggest a storage niche. Confirm the use of this opening. Furniture pairs held for review here: %d."
                    % sum(g < depth - EPS for i, g, _ in blocks),
                    [door] + [i for i, g, _ in blocks if g < depth - EPS or i in units],
                    footprint(frame),
                )
            )
            continue
        for item, side, gap, a, b in checks:
            if gap < depth - EPS:
                hits.append((door, item, side, gap))
                strip = Polygon(
                    [
                        (t + r @ np.array([x, y, 0]))[:2]
                        for x, y in [
                            (a, lo[1] - depth),
                            (b, lo[1] - depth),
                            (b, hi[1] + depth),
                            (a, hi[1] + depth),
                        ]
                    ]
                )
                notes.append(
                    Note(
                        "access",
                        f"Clearance · {gap:.1f} mm",
                        f"Measured from the {origin} along the approach axis. The threshold is {depth:g} mm. The object spans up to {b - a:.0f} mm of the {width:.0f} mm opening.",
                        [door, item],
                        strip.intersection(footprint(item)),
                        strip,
                    )
                )
            if gap >= width or any(
                w in door.operation
                for w in ["SLIDING", "FOLDING", "REVOLVING", "DOUBLE_DOOR"]
            ):
                continue
            for sign in [-1, 1]:
                if (side == "+Y" and sign < 0) or (side == "−Y" and sign > 0):
                    continue
                y = hi[1] if sign > 0 else lo[1]
                start = (t + r @ np.array([lo[0], y, 0]))[:2]
                for hinge, fan, q in fan_hits(
                    start, r[:2, 0], sign * r[:2, 1], width, footprint(item)
                ):
                    pt = start if hinge == "A" else start + r[:2, 0] * width
                    notes.append(
                        Note(
                            "swing",
                            f"Door swing · {width:.0f} mm radius",
                            "Furniture overlaps a possible 90° swing. Check the hinge position marked by the dot against the door schedule. IFC operation type — "
                            + door.operation
                            + ".",
                            [door, item],
                            q,
                            (fan, pt),
                        )
                    )
    return (
        len(doors),
        len(furniture),
        sorted(hits, key=lambda h: h[3]),
        notes,
        niches,
        deferred,
    )


def fronts(data):
    chairs = [o for o in data.values() if o.kind == "FurnishingElement"]
    for o in chairs:
        if not cabinet(o):
            continue
        # Find a separate thin, long board at the outer edge, parallel to
        # a principal local axis. Reject undivided cases and ambiguous backs.
        cut = section(o, o.lo[2] + 0.5173 * (o.hi[2] - o.lo[2]))
        axes = o.r[:2, :2]
        mid = (o.lo[:2] + o.hi[:2]) / 2
        for part in S.get_parts(cut):
            if part.geom_type != "Polygon":
                continue
            v = (np.asarray(part.exterior.coords) - mid) @ axes
            dims = np.ptp(v, axis=0)
            d = int(np.argmin(dims))
            thick, width = dims[d], dims[1 - d]
            if not (
                12 <= thick <= 35
                and 160 <= width <= 900
                and part.area > 0.9 * width * thick
            ):
                continue
            sign = np.sign(v[:, d].mean())
            if not sign:
                continue
            face = sign * (v[:, d] * sign).max()
            if abs(face) < 0.25 * np.ptp((o.vertices[:, :2] - mid) @ axes[:, d]):
                continue
            pos = np.zeros(2)
            pos[d] = face
            pos[1 - d] = v[:, 1 - d].min()
            start = mid + axes @ pos
            for other in chairs:
                if o == other or cabinet(other) or not near(o, other, width):
                    continue
                for hinge, fan, q in fan_hits(
                    start, axes[:, 1 - d], sign * axes[:, d], width, footprint(other)
                ):
                    pt = start if hinge == "A" else start + width * axes[:, 1 - d]
                    yield Note(
                        "front",
                        f"Cabinet swing · {width:.0f} mm radius",
                        f"A separate {thick:.0f} mm panel could reach this object if it swings 90° about the marked point. Verify the panel type and hinges.",
                        [o, other],
                        q,
                        (fan, pt),
                    )


def height_test(o):
    if o.base is None or o.kind not in ["FlowTerminal", "BuildingElementProxy"]:
        return
    if not re.search(
        "diffuser|диффузор|difusor|air.terminal|downlight|recessed.light|спот|light.fixture",
        o.Name,
        re.IGNORECASE,
    ):
        return
    a, b = o.lo[2] - o.base, o.hi[2] - o.base
    if b < 500:
        return Note(
            "height",
            "Low mounting height",
            f"From {a:+.0f} to {b:+.0f} mm relative to {o.level}. For ceiling fixtures, check the host and offset.",
            [o],
            footprint(o),
        )


def run(data, depth):
    d, f, hits, notes, niches, deferred = check_doors(data, depth)
    notes.extend(fronts(data))
    walls = [o for o in data.values() if o.kind == "Wall"]
    for o in data.values():
        h = height_test(o)
        if h:
            notes.append(h)
        if o.kind not in ["FurnishingElement", "FlowTerminal", "BuildingElementProxy"]:
            continue
        for w in walls:
            hit = wall_test(o, w)
            if hit:
                area, z = hit
                loc = (
                    f"{z - w.base:+.1f} mm relative to {w.level}"
                    if w.base is not None
                    else f"Z = {z:.1f} mm"
                )
                notes.append(
                    Note(
                        "wall",
                        "Wall overlap",
                        f"The overlapping area at {loc} measures {area.area / 100:.1f} cm². Check the recess, cutout or placement.",
                        [o, w],
                        area,
                        z=z,
                    )
                )
    return d, f, hits, notes, niches, deferred


def scan(path, depth=800):
    if not 0 < depth < 100000:
        raise ValueError("Depth must be greater than 0 and below 100000 mm")
    data, skipped = load(path)
    return (*check_doors(data, depth)[:3], skipped)


def report(path, depth, out):
    if not 0 < depth < 100000:
        raise ValueError("Depth must be greater than 0 and below 100000 mm")
    from view import render

    data, skipped = load(path)
    result = run(data, depth)
    render(path, depth, Path(out), data, skipped, result)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        dest = Path(sys.argv[3] if len(sys.argv) > 3 else "report.html")
        if dest.exists():
            sys.exit("Output exists. Choose a new filename.")
        report(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 800, dest)
        print(dest.resolve())
    else:
        import tkinter as tk
        from tkinter import filedialog, messagebox, simpledialog

        root = tk.Tk()
        root.withdraw()
        path = filedialog.askopenfilename(filetypes=[("IFC", "*.ifc")])
        if not path:
            sys.exit()
        depth = simpledialog.askinteger(
            "OpenBIM",
            "Approach depth on each side (mm)",
            initialvalue=800,
            minvalue=1,
            maxvalue=99999,
        )
        if depth is None:
            sys.exit()
        try:
            target = filedialog.asksaveasfilename(
                title="Save report",
                defaultextension=".html",
                filetypes=[("HTML", "*.html")],
                initialfile=Path(path).stem + "-OpenBIM.html",
            )
            if not target:
                sys.exit()
            dest = Path(target)
            if dest.suffix.lower() not in (".html", ".htm"):
                raise ValueError("Choose an HTML file")
            print("Reading IFC geometry. The report will open in your browser.", flush=True)
            report(path, depth, dest)
            webbrowser.open(dest.as_uri())
            messagebox.showinfo("Report saved", str(dest))
        except Exception as err:
            messagebox.showerror("Error", str(err))
