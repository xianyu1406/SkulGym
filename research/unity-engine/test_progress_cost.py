from unittest import TestCase
from progress_cost import cost
from late_panel import aggregate

class Progress(TestCase):
    def test_time_not_interpolated(self):
        rooms=[[100,2,'Chapter1','A'],[300,3,'Chapter2','Entry']]
        batches=[[100,100,.6],[200,100,1.],[300,100,1.3]]
        q=cost(rooms,batches,2)
        self.assertEqual(q['after_seconds'],.6)
        self.assertEqual(q['by_seconds'],1.3)
        self.assertIsNone(cost(rooms,batches,3))
        with self.assertRaises(RuntimeError):cost(rooms,batches[1:],2)
    def test_missing_stage_cannot_be_filled(self):
        def form(complete):
            bounds={'first':17,'lower':.3,'upper':.7,'setup':5.}if complete else None
            return dict(n=300,wall=3.,inclusive=9.,usable=140,peak=7,cpu=2,terminal='budget'if complete else'death',
               status={},chest=0,earlier_discard=0,milestones=dict(times={str(i):dict(combined=bounds)for i in range(2,6)}))
        a=aggregate([form(True),form(False)])
        self.assertEqual(a['stages']['4']['reached'],1)
        self.assertIsNone(a['stages']['4']['median_if_all'])
        self.assertEqual(aggregate([form(True)])['stages']['2']['median_if_all']['with_setup'],[5.3,5.7])
