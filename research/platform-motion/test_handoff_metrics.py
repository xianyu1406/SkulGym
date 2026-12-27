import unittest
from handoff_metrics import Switch,evaluate,report

def sample(t,a,b,y,other=False):
    return Switch("run",t,a,b,y,"objective",other)

class HandoffMetrics(unittest.TestCase):
    def test_unpaired_accuracy_does_not_count(self):
        q=report([sample(0,'x','b','b'),sample(1,None,'b','b'),sample(2,'d','d',None)])
        self.assertEqual((q['observed'],q['complete'],q['new_hits'],q['missing']),(3,1,1,2))
        self.assertEqual(q["conditional_bounds"],[1/3,2/3])
    def test_envelopes(self):
        for row,expect in [((None,None,None),(-1,1)),(('a','a',None),(0,0)),(('a',None,'a'),(-1,0)),
                           (('a','b','b'),(1,1)),(('a','b','c'),(0,0)),((None,'b','x'),(-1,0))]:
            self.assertEqual(sample(0,*row).bounds(),expect)
    def test_both_orders(self):
        r=evaluate([sample(0,'x','a','a'),sample(1,'b','a','b',True),sample(2,'b','b','b')])
        self.assertEqual(r['all_events']['gap'],0)
        self.assertEqual(r['without_other_intervention']['gap'],.5)
        self.assertIsNone(report([])['gap'])
    def test_wrong_inputs(self):
        q=sample(1,'y','z','z')
        self.assertRaises(ValueError,report,[q,q])
        self.assertRaises(ValueError,report,[sample(2,1,'x','x')])
        self.assertRaises(ValueError,report,[sample(True,'x','y','z')])
if __name__=='__main__':unittest.main()
