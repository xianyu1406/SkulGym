import unittest
from contact_terms import values, evaluate, fit, profile, CANDIDATES
from test_observation_packets import make_contact


class DamageTerms(unittest.TestCase):
    def test_candidates(self):
        r = dict(base=10, percent=.5, multiplier=2)
        self.assertEqual(list(values(r).values()), [10, 5, 20, 15, 10, 30])
        for f in CANDIDATES:
            self.assertIn(f, values(r))

    def test_ties_and_null_denominators(self):
        a = evaluate([2.5, 3.5, 4.15], [2, 4, 4])
        self.assertEqual(a["below_half"], 1)
        self.assertEqual(a["at_half"], 2)
        self.assertEqual(a["nearest_even"], 3)
        self.assertEqual(a["nearest_up"], 2)
        self.assertEqual(a["floor"], 2)
        self.assertIsNone(fit([])["errors"]["increment"]["mae"])

    def test_indistinguishable(self):
        rows = [dict(make_contact(), base=10, multiplier=1, percent=2, raw=20) for _ in range(4)]
        x = fit(rows, pairs=True)
        self.assertEqual(x["differences"]["product/increment"]["distinct"], 4)
        self.assertEqual(x["differences"]["neutral_sum/product"]["distinct"], 0)
        self.assertEqual(x["differences"]["neutral_sum/product"]["closer_b"], 0)

    def test_strata_and_targets(self):
        p = make_contact()
        data = [dict(p, base=10, percent=0, multiplier=4.7), make_contact(True),
                dict(p, victim=7, critical=1), dict(p, critical=1, fixed=12), dict(p, index=7, percent=float("inf"))]
        x = profile(data)
        self.assertEqual(x["nonfinite"], [7])
        self.assertEqual(x["multi_target_ticks"], 1)
        self.assertEqual(x["raw"], 141)
        self.assertEqual(x["credited"], 105)
        self.assertEqual(x["strata"]["player_basic_stratum"]["n"], 1)
        self.assertEqual(x["strata"]["player_basic_stratum"]["errors"]["increment"]["exact"], 1)
        self.assertEqual(x["strata"]["player_critical_no_extra"]["n"], 1)
        self.assertEqual(x["strata"]["player_with_fixed"]["n"], 1)
        self.assertEqual(x["strata"]["incoming_positive"]["n"], 0)
        self.assertEqual(x["strata"]["incoming"]["n"], 1)


if __name__ == "__main__":
    unittest.main()
