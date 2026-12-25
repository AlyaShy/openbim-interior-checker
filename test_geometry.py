"""Small independent IFC4 scenes, coordinates in metres."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import ifcopenshell as ifc
import numpy as np
from ifcopenshell.api import context, geometry, root, unit
from ifcopenshell.util.unit import convert_file_length_units

from checker import report, scan


def rotate(degrees):
    a = np.deg2rad(degrees)
    return np.array(
        [[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1.0]]
    )


class TestGeometry(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "проверка.ifc"

    def scene(
        self,
        *,
        origin=0.0,
        floor=0.0,
        point=(0.2, 0.35, 0),
        size=(0.2, 0.3, 1),
        theta=0,
        angle=0,
        metres=False,
        nominal=True,
        name="Box",
        kind="IfcFurniture",
    ):
        f = ifc.file(schema="IFC4")
        root.create_entity(f, ifc_class="IfcProject", name="Test")
        unit.assign_unit(f)
        ctx = context.add_context(f, context_type="Model")
        body = context.add_context(
            f,
            context_type="Model",
            context_identifier="Body",
            target_view="MODEL_VIEW",
            parent=ctx,
        )

        def add(kind, label, loc, dims, yaw):
            o = root.create_entity(f, ifc_class=kind, name=label)
            w, d, h = dims
            rep = geometry.add_wall_representation(
                f, context=body, length=w, thickness=d, height=h
            )
            geometry.assign_representation(f, product=o, representation=rep)
            m = np.eye(4)
            m[:3, :3] = rotate(angle + yaw)
            m[:3, 3] = rotate(angle) @ loc + [123.15, -47.32, 2.4]
            geometry.edit_object_placement(f, product=o, matrix=m)
            return o, rep.Items[0]

        door, solid = add("IfcDoor", "D1", (origin, 0, floor), (0.9, 0.05, 2.1), 0)
        # Shift the insertion point, keeping the visible panel fixed.
        solid.Position.Location.Coordinates = (-1000.0 * origin, 0.0, -1000.0 * floor)
        if nominal:
            door.OverallWidth = 900.0
            door.OverallHeight = 2100.0
        add(kind, name, point, size, theta)
        if metres:
            f = convert_file_length_units(f, "METER")
        f.write(str(self.path))
        return scan(self.path)[2]

    def gap(self, side, mm, **args):
        hits = self.scene(**args)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0][2], side)
        self.assertAlmostEqual(hits[0][3], mm, places=4)

    def test_rotated(self):
        self.gap("+Y", 300, angle=37)

    def test_back(self):
        self.gap("−Y", 400, angle=90, point=(0.1, -0.7, 0))

    def test_metres(self):
        self.gap("+Y", 300, angle=-35, metres=True)

    def test_centre(self):
        self.gap("+Y", 300, origin=0.45)

    def test_centre_outside(self):
        self.assertFalse(self.scene(origin=0.45, point=(1.0, 0.35, 0)))

    def test_right_origin(self):
        self.gap("+Y", 300, origin=0.9)

    def test_raised_origin(self):
        self.gap("+Y", 300, floor=1.05, size=(0.2, 0.2, 0.6))

    def test_no_nominal(self):
        self.gap("+Y", 300, origin=0.45, nominal=False)

    def test_edge(self):
        self.assertFalse(self.scene(point=(0.9, 0.2, 0), angle=25))

    def test_tiny_overlap(self):
        self.assertFalse(self.scene(point=(0.8995, 0.2, 0)))

    def test_threshold(self):
        self.assertFalse(self.scene(point=(0.2, 0.85, 0), angle=30))

    def test_inside(self):
        self.gap("Opening", 0, point=(0.1, -0.2, 0))

    def test_above(self):
        self.assertFalse(self.scene(point=(0, 0.2, 2.11)))

    def test_below(self):
        self.assertFalse(self.scene(point=(0, 0.2, -1.1)))

    def test_rotated_false_alarm(self):
        # Leftmost corner reaches x=.817 only at y=1.083. At y=.85, x>=1.05.
        self.assertFalse(self.scene(point=(1.1, 0.8, 0), theta=45, size=(0.2, 0.4, 1)))

    def test_rotated_gap(self):
        # First contact with x=.9 is at y=.5, not y=.3.
        self.gap("+Y", 450, point=(1.1, 0.3, 0), theta=45, size=(0.2, 0.4, 1))

    def test_markup(self):
        self.scene(name="<script>bad()</script>")
        out = self.path.with_suffix(".html")
        report(self.path, 800, out)
        self.assertNotIn("<script>bad()", out.read_text(encoding="utf8"))

    def test_bad_depth(self):
        for depth in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                scan(self.path, depth)

    def test_proxy(self):
        self.scene(kind="IfcBuildingElementProxy")
        out = self.path.with_suffix(".html")
        report(self.path, 800, out)
        self.assertIn("IfcBuildingElementProxy · 1", out.read_text(encoding="utf8"))
        self.assertIn("Insufficient geometry", out.read_text(encoding="utf8"))

    def test_enclosing_box(self):
        self.gap("Opening", 0, point=(-0.2, -1.0, -0.1), size=(1.5, 2.0, 2.5))
