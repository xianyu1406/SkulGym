import unittest
from terminal_amount import analysis, errors
from test_observation_packets import make_contact


def hit(index, victim=-9, raw=14, **edits):
    d = dict(make_contact(), index=index, tick=index, victim=victim, base=7, multiplier=1.5, percent=1.25, raw=raw)
    d.update(edits)
    return d


class ObservedLast(unittest.TestCase):
    def test_last_over_all_events(self):
        x = analysis([hit(0), hit(1, victim=10, raw=6), hit(2, critical=1, crit_factor=1.5, crit_percent=1, raw=20)])
        self.assertEqual(x["ordinary"]["later"]["n"], 1)
        self.assertEqual(x["ordinary"]["last"]["n"], 1)
        self.assertEqual(x["ordinary"]["later"]["errors"]["product"]["ceiling"], 1)
        self.assertEqual(x["critical"]["last"]["ceiling"], 1)
        self.assertEqual(x["ordinary"]["last"]["errors"]["product"]["target_below"], 1)
        self.assertEqual(x["mismatched"][0]["victim"], 10)

    def test_nonordinary_and_order(self):
        x = analysis([hit(0), hit(1, fixed=10), hit(2, incoming=1)])
        self.assertEqual(x["n"], 2)
        self.assertEqual(x["ordinary"]["later"]["n"], 1)
        self.assertEqual(len(x["fixed"]), 1)
        self.assertEqual(x["ordinary"]["last"]["n"], 0)
        with self.assertRaises(ValueError):
            analysis([hit(2)])

    def test_precision_and_threshold(self):
        v = errors([3.000000001, 2.25], [3, 4])
        self.assertEqual(v["ceiling"], 0)
        self.assertEqual(v["as_float"], 1)
        self.assertEqual(v["rounding_diff"], 1)
        self.assertEqual(v["target_above"], 1)

    def test_neutral_vs_product(self):
        q = analysis([hit(0), hit(1, percent=1)])
        self.assertEqual(q["ordinary"]["all"]["separated"], 1)
        self.assertEqual(q["ordinary"]["all"]["multiplied"], 1)
        self.assertEqual(q["ordinary"]["all"]["signed"], 0)


if __name__ == "__main__":
    unittest.main()
