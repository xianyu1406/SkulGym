import unittest

from dash_priority import forecast, compare, report


def row(i, direction):
    return dict(t=i, tag="episode", start="progress", form="form", previous=-1, side=1, facing=1,
                move_direction=direction, consistent=True, window=True, protected_before=False, unit7=True,
                ground=False)


class DirectionComparison(unittest.TestCase):
    def test_direction_sources(self):
        self.assertEqual(forecast(-1, 1, 1)["held_facing"], -1)
        self.assertEqual(forecast(0, 1, -1)["held_facing"], 1)
        with self.assertRaises(ValueError):
            forecast(1, 1, 2)

    def test_matching(self):
        r = report([row(0, -1), row(1, 1)])
        self.assertEqual(r["strict"]["pair"]["net"], 0)
        self.assertEqual(r["strict"]["reverse"]["pair"]["different"], 2)
        self.assertEqual(r["strict"]["pair"]["lost"], 1)
        self.assertEqual(r["strict"]["slices"]["tag"]["episode"]["pair"]["fixed"], 1)

    def test_absent_and_bad(self):
        r = compare([dict(row(0, -1), side=0)])
        self.assertEqual(r["scores"]["pressed"]["absent"], 1)
        self.assertEqual(r["scores"]["pressed"]["n"], 1)
        with self.assertRaises(ValueError):
            compare([row(1, 0)])


if __name__ == "__main__":
    unittest.main()
