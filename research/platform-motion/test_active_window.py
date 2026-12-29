import unittest

from active_window import arrival, cues, review, breakdown, actual
from cooldown_receipts import MARKS
from threat_stream import BITS


def pair(t, *, shape=True, active=True, x=3, flags=(), key=0, held=0, owner=4, ready=True, swap=False):
    offset = 1 << BITS.index("valid")
    base = 1 << MARKS.index("has_dash")
    for k in list(flags) + ["ready"] * int(ready) + ["swap"] * int(swap):
        offset |= 1 << BITS.index(k)
        base |= 1 << MARKS.index(k)
    boxes = [(18, 0, x, 0, x + 1, 1, -1, 0, int(active))] if shape else []
    return dict(t=t, room=1, player=4, flags=offset, sampled=262143, x0=0, y0=0, width=1, height=1, shield=0,
                moving=0, source=owner, box=boxes, key=key, held=held), dict(
        t=t, flags=base, dash_cd=0, swap_cd=0)


def event(k, owner=4):
    return dict(t=k, owner=owner, room=1, amount=7, previous=None, previous_age=None, readable=True)


def roll(pairs, effects):
    a, b = zip(*pairs, strict=True)
    r = review(a, b, effects)
    return r, breakdown([r])


class CurrentActivity(unittest.TestCase):
    def test_eta_swept(self):
        body = -1, 0, 1, 1
        self.assertEqual(arrival(body, (1, 0, 6, 0, 8, 1, -1, 0, 1))["step"], 5)
        self.assertEqual(arrival(body, (1, 0, 1, 0, 2, 1, 2, 0, 1))["eta"], 0)
        self.assertEqual(arrival(body, (1, 0, 3, 0, 4, 1, -9, 0, 1))["step"], 1)
        self.assertIsNone(arrival(body, (1, 0, 4, 5, 5, 6, -1, 0, 1)))

    def test_no_future_visibility_requirement(self):
        a, stats = roll([pair(0, x=2), pair(1, shape=False)], [event(1)])
        self.assertEqual(stats["one"], 1)
        self.assertEqual(stats["samples"], 1)
        self.assertEqual(stats["alarm"]["1"]["active"]["gone_next"], 1)
        self.assertEqual(stats["alarm"]["1"]["active"]["hit"], 1)
        self.assertEqual(stats["alarm"]["3"]["active"]["censored"], 1)
        b, _ = roll([pair(0, x=2), pair(1, x=-5, owner=99)], [])
        self.assertEqual(a["samples"][0]["cue"], b["samples"][0]["cue"])

    def test_signal_with_no_capacity_and_wrong_source(self):
        a, q = roll([pair(0, x=2, ready=False), pair(1, shape=False)], [event(1, 10)])
        self.assertEqual(q["one"], 0)
        self.assertEqual(q["alarm"]["1"]["active"]["hit"], 0)
        self.assertEqual(q["alarm"]["1"]["any"]["with_dash"], 0)
        self.assertEqual(q["alarm"]["1"]["any"]["with_swap"], 0)

    def test_repeated_predictions_per_hit(self):
        data = [pair(i, x=6-i, ready=False, swap=(i == 0)) for i in range(5)] + [pair(5, shape=False)]
        a, stats = roll(data, [event(5)])
        result = stats["windows"]["all"]["3-6"]["active"]["exact"]
        self.assertEqual(result, dict(positive=1, dash=0, swap=1, free_action=1))
        self.assertEqual(stats["one_with_action"], 0)
        self.assertEqual(stats["exact"]["5"]["with_resource"], 1)
        self.assertEqual(len(a["injuries"]), 1)

    def test_ready_but_already_dodging(self):
        r = cues(*pair(0, active=False, flags=("evading",)))
        self.assertFalse(r["free"])
        self.assertFalse(r["dash"])
        self.assertIsNone(r["active"])
        self.assertEqual(r["any"], 2)

    def test_bound_press(self):
        frames = [pair(0, key=32)[0], pair(1, held=32)[0], pair(2, flags=("evading",))[0]]
        a = actual(frames, 0)
        self.assertEqual(a["lag"], 2)
        frames[1]["held"] = 0
        a = actual(frames, 0)
        self.assertFalse(a["ack"])
        self.assertEqual(a["cut"], "readback")
        self.assertIsNone(a["lag"])


if __name__ == "__main__":
    unittest.main()
