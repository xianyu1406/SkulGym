import unittest
from cohort_contract import Segment
from queue_example import break_down,ratio,study,interrupted,main

class QueueFactors(unittest.TestCase):
    def pair(self,n=4,wall=10):
        return break_down([Segment(1,0,4,8,n,'death'),Segment(2,1,8,14,0,'budget')],clients=2,wall=wall)
    def test_accounting(self):
        q=self.pair()
        self.assertAlmostEqual(q['fraction'],4/22)
        self.assertEqual(q['client_seconds'],11)
        self.assertAlmostEqual(q['concurrency'],1.1)
        self.assertEqual(q['lane_hz'],2)
        self.assertEqual(q['usable_hz'],.4)
        self.assertAlmostEqual(q['fraction_of_capacity'],.55)
        self.assertEqual(q['stops'],1)
    def test_crossover(self):
        q=ratio([self.pair(),self.pair()],[self.pair(8),self.pair(2)])
        self.assertAlmostEqual(q['usable_hz'],1.)
        self.assertAlmostEqual(q['fraction'],1.)
        v=ratio([self.pair()],[self.pair(8,20)])
        self.assertEqual(v['usable_hz'],1.)
        self.assertEqual(v['concurrency'],.5)
        self.assertEqual(v['fraction'],2.)
    def test_denominator(self):
        self.assertIsNone(ratio([self.pair(0)],[self.pair()])['usable_hz'])
        self.assertEqual(ratio([self.pair()],[self.pair(0)])['usable_hz'],0.)
        with self.assertRaises(ValueError):ratio([],[])
        with self.assertRaises(ValueError):ratio([self.pair()],[self.pair(),self.pair()])
    def test_frozen_coverage(self):
        result=main()
        self.assertEqual(result['totals']['started'],36)
        self.assertEqual(result['totals']['timed_groups'],5)
        self.assertEqual(result['totals']['partial'],1)
        self.assertEqual(result['totals']['controls_including_partial'],1318301)
        self.assertEqual(result['totals']['observations_including_partial'],799673)
        self.assertEqual(len(result['first_order']),3)
        self.assertEqual(list(result['two_orders']),['independent / group'])
        self.assertAlmostEqual(result['two_orders']['independent / group']['usable_hz'],.9891236015294032)
    def test_assignment(self):
        row=dict(condition='group',width=1,wall=3.,intervals=[[1,0,2,8,4,'budget']])
        with self.assertRaises(ValueError):study([row,{**row,'intervals':row['intervals']+[[1,2,3,1,1,'budget']]}])
        with self.assertRaises(ValueError):study([row,row,{**row,'condition':'immediate'}])
        self.assertEqual(study([row,{**row,'condition':'independent'}])['totals']['inputs'],16)
    def test_interruption(self):
        order=['independent','group','immediate','group','independent']
        rows=[dict(condition=k,width=2,wall=12,intervals=[[z%2+1,z,z+1,5,2,'budget']for z in range(6)])for k in order]
        q=dict(reason='resource_hold',assigned=6,condition='immediate',clients=[[2,3,1,'partial']])
        a=interrupted(rows[:3],q)
        self.assertEqual(a['totals']['not_started'],17)
        self.assertIsNone(a['two_orders'])
        with self.assertRaises(ValueError):interrupted(rows,q|{'clients':q['clients']*2})
        q['clients']+=[[i,8,3,'budget']for i in (1,3,4,5,6)]
        z=interrupted(rows,q)
        self.assertEqual(z['totals']['started'],36)
        self.assertEqual(z['totals']['controls_including_partial'],193)
        self.assertEqual(z['totals']['partial'],1)
        self.assertEqual(list(z['two_orders']),['independent / group'])
        self.assertNotIn('immediate',z['two_orders'])
if __name__=='__main__':unittest.main()
