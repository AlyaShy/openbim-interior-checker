import unittest

from checker import scan


class TestDemo(unittest.TestCase):
    def test_limit(self):
        self.assertEqual(scan("demo.ifc", 500)[2], [])

    def test_default(self):
        d, f, h, s = scan("demo.ifc")
        self.assertEqual((d, f, len(h), len(s)), (1, 4, 1, 1))
        self.assertEqual(h[0][1].Name, "Cabinet")
        self.assertAlmostEqual(h[0][3], 500)
        self.assertEqual(s[0][0].Name, "Missing body")

    def test_both(self):
        self.assertEqual(
            {(b.Name, y) for a, b, y, g in scan("demo.ifc", 1000)[2]},
            {("Cabinet", "+Y"), ("Chair", "−Y")},
        )
