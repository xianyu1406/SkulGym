import unittest
from jump_witness import SIGNALS
from plan_layers import f32, proposed, progress, response, movement_change


def state(t, key, held=0, floor=0, **extra):
    meta = 1 << SIGNALS.index("seen")
    if floor >= 0:
        meta |= 1 << SIGNALS.index("ground")
    return dict(dict(t=t, key=key, held=held, meta=meta, room=1, player=4, epoch=0, form="a",
                     version=3, sampled=262143, floor=floor, taken=0, locked=False, roof=False,
                     ground_jump=0, air_jump=0, drop=0, unclassified=0, impulse=0), **extra)


def mark(target=2, actor=0):
    return dict(to=str(target), requested="1", fought=str(int(bool(actor))), battleActor=str(actor))


class PlanLayers(unittest.TestCase):
    def test_threshold_and_trap(self):
        raw = dict(valid=1, departure=f32(.06), key=24)
        w = dict(x=0, walk=.08)
        s = dict(ground=1, ceiling=0, held=0, left=0, right=1)
        self.assertEqual(proposed(raw, w, s, 1), dict(kind="follow", key=24, raw=24))
        self.assertEqual(proposed(raw, w, dict(s, ceiling=1), 1)["key"], 8)
        approach = dict(raw, departure=.0601, key=2)
        self.assertEqual(proposed(approach, w, s, 1)["kind"], "wall")
        self.assertEqual(proposed(approach, w, dict(s, right=0), 1)["kind"], "approach")
        self.assertIsNone(proposed(dict(valid=0), w, s, 1)["key"])

    def test_contact_link(self):
        a = [state(0, 24), state(1, 0, 24, -1, drop=1)]
        self.assertTrue(response(a, 0)["matched"])
        self.assertIsNone(response([state(0, 24, held=16)], 0)["matched"])
        self.assertEqual(response([state(0, 24), state(1, 0, held=0)], 0)["kind"], "readback")

    def test_landing_before_new_choice(self):
        a = [state(0, 1), state(1, 0, 1, -1, roof=True), state(2, 2, 0, 1),
             state(3, 2, 2, 2, taken=3)]
        z = progress(a, {0: mark(), 2: mark(7)}, 0, 0, 1, 2, {0, 2})
        self.assertTrue(z["initial_next"])
        self.assertFalse(z["initial_goal"])
        self.assertEqual(z["goal"], 3)
        self.assertEqual(z["goal_changed"], 2)
        self.assertEqual(z["first_reversal"], 2)
        self.assertEqual(z["initial_harm"], 0)
        self.assertFalse(z["initial_reversal"])
        self.assertEqual(z["harm"], 3)

    def test_reversal_return_censor(self):
        a = [state(0, 1), state(1, 2, 1, -1), state(2, 2, 2, 0), state(3, 2, 2, 1, version=4)]
        z = progress(a, {0: mark(2, 38), 2: mark(2, 99)}, 0, 0, 1, 2, {0})
        self.assertTrue(z["initial_return"])
        self.assertTrue(z["initial_reversal"])
        self.assertEqual(z["reason"], "graph")
        self.assertEqual(z["switched"], 2)
        self.assertIsNone(z["next"])

    def test_unknown_is_not_success(self):
        z = progress([state(0, 2), state(1, 2, 2, -1), state(2, 0, 1, 1)],
                     {0: mark()}, 0, 0, 1, 2, {0})
        self.assertEqual(z["reason"], "readback")
        self.assertIsNone(z["next"])
        self.assertFalse(z["initial_goal"])
        v = dict(valid=0, complete=0, work=10, limit=0)
        a = movement_change(dict(old=v, new=dict(v, work=8)))
        self.assertFalse(a["move"])
        self.assertTrue(a["work"])


if __name__ == "__main__":
    unittest.main()
