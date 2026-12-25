"""Cross-check 3D clipping against an independent 2D GEOS calculation."""

import unittest

import numpy as np
from shapely.geometry import Polygon, box

from checker import nearest


class TestReference(unittest.TestCase):
    def test_1000_prisms(self):
        rng = np.random.default_rng(42)
        lo = np.zeros(3)
        hi = np.array([900.0, 50.0, 2100.0])
        strip = box(0, -10000, 900, 10000)
        faces = [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7]]
        for i in range(4):
            j = (i + 1) % 4
            faces.extend([[i, j, i + 4], [j, j + 4, i + 4]])
        for i in range(1000):
            w, d = rng.uniform(100, 1100, 2)
            a = rng.uniform(0, 2 * np.pi)
            s, c = np.sin(a), np.cos(a)
            xy = np.array([[0, 0], [w, 0], [w, d], [0, d]]) @ [
                [c, s],
                [-s, c],
            ] + rng.uniform(-1500, 1900, 2)
            verts = np.vstack([np.column_stack([xy, [z] * 4]) for z in [0, 1000]])
            actual = nearest(verts, np.array(faces), lo, hi, 800)
            section = Polygon(xy).intersection(strip)
            if section.is_empty or section.bounds[2] - section.bounds[0] < 1:
                self.assertIsNone(actual, i)
                continue
            _, low, _, high = section.bounds
            gap = max(low - 50, -high, 0)
            if gap >= 800:
                self.assertIsNone(actual, i)
            else:
                self.assertIsNotNone(actual, i)
                self.assertAlmostEqual(actual[1], gap, places=5, msg=i)
                self.assertEqual(
                    actual[0], "+Y" if low > 50 else "−Y" if high < 0 else "Opening"
                )
