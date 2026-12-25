"""Read one IFC model. Coordinates and elevations are in millimetres."""

from dataclasses import dataclass

import ifcopenshell
import numpy as np
from ifcopenshell import geom
from ifcopenshell.util.element import get_container, get_type
from ifcopenshell.util.placement import get_local_placement
from ifcopenshell.util.shape import get_faces, get_shape_matrix, get_vertices
from ifcopenshell.util.unit import calculate_unit_scale


@dataclass(eq=False)
class Object:
    id: int
    Name: str
    Tag: str
    GlobalId: str
    kind: str
    level: str
    base: float | None
    vertices: np.ndarray
    faces: np.ndarray
    r: np.ndarray
    opening: int | None = None
    operation: str = ""

    def __post_init__(self):
        self.lo = self.vertices.min(0)
        self.hi = self.vertices.max(0)


def load(path):
    model = ifcopenshell.open(str(path))
    settings = geom.settings()
    scale = calculate_unit_scale(model) * 1000
    data, skipped = {}, []
    kinds = [
        "Door",
        "FurnishingElement",
        "Wall",
        "Column",
        "FlowTerminal",
        "BuildingElementProxy",
        "Covering",
        "Window",
    ]

    def read(o, kind):
        if o.id() in data:
            return
        try:
            shape = geom.create_shape(settings, o)
            mat = get_shape_matrix(shape)
            r = mat[:3, :3]
            v = (get_vertices(shape.geometry) @ r.T + mat[:3, 3]) * 1000
            f = get_faces(shape.geometry).copy()
            if not len(v) or not len(f) or not np.isfinite(v).all():
                raise ValueError("No usable mesh")
            if kind == "Door" and abs(r[2, 2]) < 0.9999:
                raise ValueError("Sloped door")
            container = get_container(o, ifc_class="IfcBuildingStorey")
            level, base = "", None
            if container:
                level = container.Name or ""
                if container.ObjectPlacement and container.ObjectPlacement.is_a(
                    "IfcLocalPlacement"
                ):
                    base = (
                        float(get_local_placement(container.ObjectPlacement)[2, 3])
                        * scale
                    )
                elif container.Elevation is not None:
                    base = container.Elevation * scale
            item = Object(
                o.id(),
                o.Name or o.is_a(),
                getattr(o, "Tag", None) or "",
                o.GlobalId,
                kind,
                level,
                base,
                v,
                f,
                r,
            )
            if kind == "Door":
                item.operation = (
                    getattr(o, "OperationType", None)
                    or getattr(get_type(o), "OperationType", None)
                    or "NOTDEFINED"
                )
                links = o.FillsVoids
                if len(links) == 1:
                    opening = links[0].RelatingOpeningElement
                    read(opening, "Opening")
                    if opening.id() in data:
                        item.opening = opening.id()
            data[o.id()] = item
        except Exception as exc:
            skipped.append((o, str(exc)[:160]))

    for kind in kinds:
        for obj in model.by_type("Ifc" + kind):
            read(obj, kind)
    return data, skipped
