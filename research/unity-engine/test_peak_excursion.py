import unittest

import numpy as np
from peak_excursion import MIB, pulse
from peak_phase import DT


class ExcursionTests(unittest.TestCase):
    def make(self):
        a = dict(map=np.array([1, 1, 0]), room=np.array([1, 1, 1]))
        v = np.zeros(15, dtype=DT)
        v["tick"] = np.arange(len(v)) // 5
        v["part"] = np.arange(len(v)) % 5
        v["wall"] = 10*np.arange(len(v))
        v["private"] = 20*MIB
        v["private"][6:11] = 148*MIB
        v["private"][11:] = 84*MIB
        v["high"][:6] = 40*MIB
        v["high"][6:] = 148*MIB
        return v, a

    def test_peak_is_not_allocation(self):
        t, a = self.make()
        q = pulse(t, a, 1000)
        crest = q["crest"]
        self.assertEqual(len(q["extremes"]), 2)
        self.assertEqual(crest["rise"], 108*MIB)
        self.assertEqual(crest["change"], 128*MIB)
        self.assertEqual(crest["part"], "sense")
        self.assertEqual(crest["next_switch"]["offset_left"], 0)
        self.assertIsNone(crest["previous_switch"])
        self.assertEqual(crest["half_or_below"]["elapsed_ms"], 50)
        self.assertEqual(crest["half_or_below"]["controls"], 1)
        self.assertEqual(crest["end_relative"], 44*MIB)

    def test_censored_end(self):
        t, a = self.make()
        t["private"][11:] = 147*MIB
        self.assertIsNone(pulse(t, a, 1000)["crest"]["half_or_below"])

    def test_vanished_within_one_interval(self):
        t, a = self.make()
        t["private"][6:] = 21*MIB
        g = pulse(t, a, 1000)
        self.assertEqual(g["crest"]["half_or_below"]["elapsed_ms"], 0)
        self.assertTrue(g["crest"]["below_previous"])
        self.assertFalse(g["extremes"])

    def test_no_increase(self):
        t, a = self.make()
        t["high"][:] = 300*MIB
        result = pulse(t, a, 1000)
        self.assertIsNone(result["crest"])
        self.assertEqual(result["new"], 0)
        self.assertEqual(len(result["extremes"]), 2)

    def test_ambiguity_and_boundaries(self):
        t, a = self.make()
        t["high"][12:] = 256*MIB
        # On equal increments take the first. Neither the initial high nor
        # a subsequent tie should be included again in the maximum.
        self.assertEqual(pulse(t, a, 1000)["crest"]["index"], 6)
        t["high"][12:] = 257*MIB
        crest = pulse(t, a, 1000)["crest"]
        self.assertEqual(crest["previous_switch"]["left"], 1)
        self.assertIsNone(crest["next_switch"])
        self.assertEqual(crest["room"], 1)
        self.assertTrue(crest["no_map"])

    def test_reject_broken_order(self):
        v, a = self.make()
        self.assertRaises(ValueError, pulse, v, a, 0)
        self.assertRaises(ValueError, pulse, v[:-1], a, 1)
        for column in ("tick", "part", "wall", "private", "high"):
            u = v.copy()
            u[column][7] = -1
            with self.subTest(column=column):
                self.assertRaises(ValueError, pulse, u, a, 1)


if __name__ == "__main__":
    unittest.main()
