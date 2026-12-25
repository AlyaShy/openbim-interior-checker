import ifcopenshell as ifc
import numpy as np
from ifcopenshell.api import context, geometry, root, unit

f = ifc.file(schema="IFC4")
root.create_entity(f, ifc_class="IfcProject", name="Interior test")
unit.assign_unit(f)
model = context.add_context(f, context_type="Model")
body = context.add_context(
    f,
    context_type="Model",
    context_identifier="Body",
    target_view="MODEL_VIEW",
    parent=model,
)


def add(kind, name, x, y, z, w, d, h):
    obj = root.create_entity(f, ifc_class=kind, name=name)
    rep = geometry.add_wall_representation(
        f, context=body, length=w, thickness=d, height=h
    )
    geometry.assign_representation(f, product=obj, representation=rep)
    m = np.eye(4)
    m[:3, 3] = x, y, z
    geometry.edit_object_placement(f, product=obj, matrix=m)
    return obj


door = add("IfcDoor", "D01", 0, 0, 0, 0.9, 0.05, 2.1)
door.OverallWidth = 900.0
door.OverallHeight = 2100.0
add("IfcFurniture", "Cabinet", 0.35, 0.55, 0, 0.7, 0.4, 1.8)
add("IfcFurniture", "Chair", 0, -1.3, 0, 0.4, 0.4, 0.8)
add("IfcFurniture", "Upstairs", 0, 0.2, 3, 0.6, 0.4, 1)
add("IfcFurniture", "Side", 1, 0.15, 0, 0.5, 0.5, 1)
root.create_entity(f, ifc_class="IfcFurniture", name="Missing body")
f.write("demo.ifc")
