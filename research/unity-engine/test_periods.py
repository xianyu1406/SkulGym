from unittest import TestCase
from clock_accounting import schedule,ranges
import math

class VariableFixedStep(TestCase):
    def test_natural_transition(self):
        dt=[.016,0.,.005,.016];h=[.016,10.,.005,.016]
        out=list(schedule(.007,dt,h))
        self.assertEqual([r.callbacks for r in out],[1,0,2,1])
        self.assertAlmostEqual(out[-1].residual,.002)
        low,high=ranges(h,[1,0,2,1],dt)
        self.assertLessEqual(low,.007)
        self.assertGreater(high,.007)
    def test_pause_never_fabricates(self):
        values=list(schedule(.007,[0.]*600,[10.]*600))
        self.assertEqual(sum(q.callbacks for q in values),0)
        self.assertEqual(values[-1].residual,.007)
    def test_precision_and_missing(self):
        self.assertIsNone(ranges([.5,.5],[0,3],[.25,.25]))
        with self.assertRaises(ValueError):list(schedule(.003,[.1],[0]))
        with self.assertRaises(ValueError):list(schedule(.003,[.1,.2],[.1]))
        with self.assertRaises(ValueError):list(schedule(.003,[math.nan],[.2]))
