import unittest
from test_flight_projection import path
from phase_rollout import MODES,rate,verify,classify_trajectory,consolidate
from test_jump_witness import flat


class RatesTest(unittest.TestCase):
    def test_rate_types(self):
        normal=dict(has_animation=True,animation=1/60)
        self.assertEqual(rate(normal),"normal")
        self.assertEqual(rate(dict(normal,animation=0)),"stopped")
        self.assertEqual(rate(dict(normal,animation=.01)),"slow")
        self.assertEqual(rate(dict(normal,has_animation=False)),"absent")
        self.assertEqual(rate(dict(normal,animation=.03)),"fast")

    def test_comparator_reproduction(self):
        modes={k:path()for k in MODES}
        actual=dict(feedback=path(),carry=path(),turn_carry=path())
        stamps=[dict(has_animation=True,animation=1/60,global_dt=1/60)]
        self.assertEqual(verify({0:modes},{0:actual},stamps)["initial_parity"],1)
        modes["held"][1]["x"]=50
        with self.assertRaises(ValueError):verify({0:modes},{0:actual},stamps)
        stamps[0]["animation"]=.005
        self.assertEqual(verify({0:modes},{0:actual},stamps)["all"],1)

    def test_visible_delay(self):
        q=dict(t=0,observed=3,correct_event=True,instant=True,same_body=True,same_scene=True,no_extra=True)
        rows=flat();times=[dict(has_animation=True,animation=1/60,global_dt=1/60)for r in rows]
        times[2]["animation"]=.005
        a=classify_trajectory(q,rows,times,"case")
        self.assertTrue(a["uniform"]and a["delayed_change"])
        self.assertFalse(a["uncertain"])
        self.assertIsNone(a["repeat"])
        self.assertEqual(a["when"],"normal")
        rows[1]["key"]=1
        self.assertFalse(classify_trajectory(q,rows,times,"case")["uniform"])

    def test_empty(self):
        self.assertEqual(consolidate([])["uniform"]["n"],0)


if __name__=="__main__":unittest.main()
