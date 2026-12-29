import io
import math
import unittest

from descent_decisions import FIELDS, ROUTE, one_plan
from planner_outcomes import ground


def source(**edits):
    obj = dict.fromkeys(FIELDS, 0)
    obj.update(score=math.inf, key=-1)
    obj.update(edits)
    return io.BytesIO(ROUTE.pack(*(obj[k] for k in FIELDS)))


class MissingPlan(unittest.TestCase):
    def test_explicit_absence(self):
        v = ground(source(work=19, limit=1))
        self.assertIsNone(v["score"])
        self.assertEqual(v["score_status"], "no_route")
        self.assertEqual(v["work"], 19)

    def test_disallow_other_nonfinite(self):
        for k in (dict(key=0), dict(score=-math.inf), dict(score=math.nan), dict(valid=1), dict(depth=1),
                  dict(boundary=1), dict(aim=math.nan), dict(score=4, cost=math.inf), dict(work=-1)):
            with self.assertRaises(ValueError):
                ground(source(**k))
        with self.assertRaises(ValueError):
            ground(io.BytesIO(b""))

    def test_identical_legacy(self):
        v = dict(score=112.5, work=17, key=24, valid=1, complete=1, depth=2, duration=10)
        self.assertEqual(ground(source(**v)), one_plan(source(**v)))


if __name__ == "__main__":
    unittest.main()
