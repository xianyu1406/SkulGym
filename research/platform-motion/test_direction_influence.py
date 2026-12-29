import unittest
from direction_influence import signal, source, STAGES, pulse, options


def source_map(**change):
    values = {k:0 for k in STAGES}
    values.update(nav=-2147483648,fight=-2147483648)
    values.update(change)
    return values


def scene(held=1, face=1, allowed=1, active=0):
    return dict(prior=held, form="test", body=dict(canDash=allowed, dashLeft=active, facing=face))


def result(path, key, risk, price):
    plan = dict(id=-71, actor=0, path=path, mask=key, x=9, y=10, cost=price, first=7, risk=risk)
    return dict(result=dict(selected=0, base=0),
                options={k:dict(plan) for k in ("inc","joint","attack","safe")})


class Influence(unittest.TestCase):
    def test_contact_eligibility(self):
        self.assertEqual(signal(scene()), (True,True))
        for q in (scene(held=3),scene(held=0),scene(held=2)):
            self.assertEqual(signal(q), (True,False))
        for q in (scene(face=0),scene(allowed=0),scene(active=5)):
            self.assertEqual(signal(q), (False,False))

    def test_source_is_earliest_observed_channel(self):
        self.assertEqual(source(source_map()), "none")
        self.assertEqual(source(source_map(core=34, nav=1, fight=34)), "fight")
        self.assertEqual(source(source_map(core=34, nav=34, fight=34)), "both")
        self.assertEqual(source(source_map(core=1, nav=34, protect=34, resolve=34)), "protect")

    def test_offline_shift(self):
        q = dict(scene(), **result(9,34,0,42))
        b = result(4,2,5,41)
        r = pulse(14,q,b,dict(raw=34,pressed=True))
        self.assertTrue(r["motion_changed"])
        self.assertTrue(r["baseline_observed"])
        self.assertFalse(r["simulated_observed"])
        self.assertTrue(r["tests"]["selected"]["more"])
        self.assertFalse(r["actor_changed"])

    def test_distinct_cost_does_not_change_mask(self):
        q = dict(scene(), **result(9,34,0,42))
        r = pulse(15,q,result(9,34,0,43),dict(raw=2,pressed=False))
        self.assertFalse(r["motion_changed"])
        self.assertTrue(r["any_change"])
        self.assertTrue(r["tests"]["joint"]["score"])

    def test_no_effect_outside_change(self):
        q = dict(scene(held=2), **result(4,2,0,42))
        with self.assertRaises(ValueError):
            pulse(16,q,result(4,2,1,42),dict(raw=2,pressed=False))
        q["prior"] = 1
        with self.assertRaises(ValueError):
            pulse(16,q,result(4,2,1,42),dict(raw=2,pressed=False))


if __name__ == "__main__":
    unittest.main()
