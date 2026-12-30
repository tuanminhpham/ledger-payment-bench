"""Local tests for visibility, calibration and ranking. No third-party runtime."""
import unittest
from rank import Rank, History


class TestRank(unittest.TestCase):
    def test_cutoffs(self):
        h = History(1000)
        for t, r in ((9.9, 9.95), (9.899, 10.001)):
            with self.assertRaises(ValueError):
                h.add(9.99, 10., [(t, r, 1)])
        row = h.add(9.99, 10., [(9.899, 10., 1)])
        self.assertAlmostEqual(row[3], .001)
        self.assertEqual(row[4:6], (2, 2))
        with self.assertRaises(ValueError):
            h.add(10., 11., [])

    def test_projection(self):
        r = Rank(900, {"900": .80})
        a = r.add(10., 10.1, [])
        self.assertEqual(set(r.at(a, 0.).values()), {-999.})
        b = r.add(10.19, 10.2, [(2., 2.2, 1), (6.8, 7., 1)])
        self.assertAlmostEqual(b["_lead"], .8)
        self.assertAlmostEqual(b["fixed"], 0.)
        self.assertAlmostEqual(b["pulse"], -.07)
        self.assertTrue(0. < b["learned"] < 1.)

    def test_controls(self):
        for cap, fitted in ((900, .76), (1000, .68)):
            r = Rank(cap)
            self.assertEqual(r.fixed, fitted)
            b = r.add(10., 10.1, [(10.7 - cap / 200, 8., 1)])
            fresh, old = r.at(b, .01), r.at(b, .86)
            self.assertAlmostEqual(fresh["learned"], fresh["static"])
            self.assertAlmostEqual(fresh["expiry"], fresh["fixed"])
            self.assertLess(old["learned"], fresh["learned"])
            self.assertLess(old["expiry"], fresh["expiry"])
            self.assertGreater(r.at(b, .01, 2)["learned"], fresh["learned"])
            for k in ("fixed", "pulse", "static"):
                self.assertEqual(old[k], fresh[k])
            with self.assertRaises(ValueError):
                r.at(b, .01, 0)


if __name__ == "__main__":
    unittest.main()
