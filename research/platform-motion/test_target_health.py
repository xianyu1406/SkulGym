import unittest

from target_health import check, breakdown, target
from test_terminal_amount import hit


def row(t, hp=None, **extra):
    enemies = [] if hp is None else [(-9, 0, 0, 0, 0, hp, 200, 1, 3, 1, 1, 0, 0, 0, 1, 2, 3, 4)]
    v = dict(t=t, room=1, player=15, enemy=enemies, sampled=262143, held=0, key=0)
    v.update(extra)
    return v


class ReceiptHP(unittest.TestCase):
    def test_shared_target_same_control(self):
        data = [row(0, 50), row(1, 22)]
        q = check(data, [hit(0), dict(hit(1),tick=0)])
        self.assertEqual(q[0]["n"], 2)
        self.assertTrue(q[0]["read_match"])
        self.assertEqual(q[0]["projected"], 28)
        self.assertFalse(q[0]["unexplained"])
        self.assertEqual(breakdown(q)["ordinary"]["counts"]["multiple"], 1)

    def test_ceiling_clipped(self):
        q = check([row(0, 8),row(1)], [hit(0,raw=8)])[0]
        self.assertFalse(q["paired"])
        self.assertTrue(q["mismatch"])
        self.assertTrue(q["absent_next"])
        self.assertFalse(q["unexplained"])
        self.assertTrue(q["equal"])
        self.assertIsNone(q["observed"])

    def test_not_a_death_assumption(self):
        a = [row(0, 80), row(1, 70), row(2, 56)]
        q = check(a,[hit(0,raw=10),hit(1)])
        self.assertTrue(q[0]["counter"])
        self.assertFalse(q[0]["last"])
        self.assertEqual(q[0]["next_tick"], 1)
        self.assertTrue(q[1]["last"])
        self.assertTrue(q[1]["paired"])

    def test_missing_and_discontinuity(self):
        v = check([row(0),row(1,4)], [hit(0)])[0]
        self.assertIsNone(v["capped"])
        self.assertIsNone(v["observed"])
        x = check([row(0,16),row(1,2,room=2)], [hit(0)])[0]
        self.assertEqual(x["status"], "room")
        self.assertFalse(x["read_match"])

    def test_different_entity(self):
        a = [row(0, 91),row(1,77)]
        q = check(a,[hit(0, victim=500)])[0]
        self.assertIsNone(q["first"])
        a[0]["enemy"] *= 2
        with self.assertRaises(ValueError):
            target(a[0],-9)

    def test_extras_not_mixed(self):
        a = check([row(0, 35),row(1, 12)], [hit(0,raw=23,fixed=9)])[0]
        self.assertFalse(a["ordinary"])
        self.assertTrue(a["read_match"])
        self.assertIsNone(a["projected"])


if __name__ == "__main__":
    unittest.main()
