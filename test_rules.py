"""Regression cases for automatic classifications and collision geometry."""

import unittest
import numpy as np
from shapely.geometry import box
from model import Object
from checker import check_doors, wall_test, height_test, fronts, fan_hits, section


def block(index, kind, name, lo, hi):
    verts = np.array(
        [
            [x, y, z]
            for z in [lo[2], hi[2]]
            for x, y in [(lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])]
        ],
        float,
    )
    faces = [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7]]
    for i in range(4):
        j = (i + 1) % 4
        faces.extend([[i, j, i + 4], [j, j + 4, i + 4]])
    return Object(
        index,
        name,
        str(index),
        str(index),
        kind,
        "L1",
        0,
        verts,
        np.array(faces),
        np.eye(3),
    )


class TestRules(unittest.TestCase):
    def setUp(self):
        self.door = block(1, "Door", "Проём", (0, 0, 0), (900, 100, 2100))
        self.wardrobe = block(
            2, "FurnishingElement", "PAX", (1, 5, 0), (895, 600, 2400)
        )
        self.data = {1: self.door, 2: self.wardrobe}

    def test_niche(self):
        _, _, h, n, m, s = check_doors(self.data, 800)
        self.assertEqual((len(h), len(n), len(m), len(s)), (0, 1, 1, 1))

    def test_real_door_stays(self):
        self.door.Name = "Interior door"
        self.assertEqual(len(check_doors(self.data, 800)[2]), 1)

    def test_small_cabinet_stays(self):
        self.data[2] = block(2, "FurnishingElement", "PAX", (1, 5, 0), (500, 600, 2400))
        self.assertFalse(check_doors(self.data, 800)[4])

    def test_wall_area(self):
        wall = block(3, "Wall", "W", (800, -50, 0), (950, 800, 3000))
        self.assertAlmostEqual(wall_test(self.wardrobe, wall)[0].area, 95 * 595)

    def test_touch_is_not_clash(self):
        wall = block(3, "Wall", "W", (895, -50, 0), (950, 800, 3000))
        self.assertIsNone(wall_test(self.wardrobe, wall))

    def test_separate_levels(self):
        wall = block(3, "Wall", "W", (800, 0, 2500), (950, 800, 3000))
        self.assertIsNone(wall_test(self.wardrobe, wall))

    def test_low_diffuser(self):
        obj = block(4, "FlowTerminal", "Diffuser", (0, 0, 3890), (100, 100, 3940))
        self.assertIsNone(height_test(obj))
        obj.base = 3900.0
        self.assertIn("+40", height_test(obj).text)
        obj.Name = "Floor drain"
        self.assertIsNone(height_test(obj))

    def test_use_opening(self):
        self.data[3] = block(3, "Opening", "O", (50, 0, 0), (850, 80, 2090))
        self.door.opening = 3
        self.data[2] = block(
            2, "FurnishingElement", "Cupboard", (100, 480, 0), (300, 680, 2000)
        )
        self.assertAlmostEqual(check_doors(self.data, 800)[2][0][3], 400)

    def test_only_one_hinge(self):
        hits = list(
            fan_hits(
                np.zeros(2),
                np.array([1, 0]),
                np.array([0, 1]),
                800,
                box(20, 610, 60, 650),
            )
        )
        self.assertEqual([x[0] for x in hits], ["A"])

    def test_panel_vs_solid(self):
        obstacle = block(
            9, "FurnishingElement", "Table", (80, -270, 0), (200, -130, 600)
        )
        self.assertEqual(list(fronts({2: self.wardrobe, 9: obstacle})), [])
        panel = block(5, "FurnishingElement", "PAX", (0, -19, 0), (250, 0, 2250))
        body = block(6, "FurnishingElement", "Case", (0, 3, 0), (250, 600, 2300))
        panel.vertices = np.vstack([panel.vertices, body.vertices])
        panel.faces = np.vstack([panel.faces, body.faces + 8])
        panel.__post_init__()
        self.assertEqual(len(list(fronts({5: panel, 9: obstacle}))), 2)

    def test_cut_above(self):
        self.assertTrue(section(self.wardrobe, 2410).is_empty)
