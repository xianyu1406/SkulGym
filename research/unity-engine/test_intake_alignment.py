from intake_alignment import evaluate,transition,verify,M
from intake_evidence import bracket
from resources import Guard
import unittest

class Sampling(unittest.TestCase):
    def test_measurement(self):
        self.assertEqual(evaluate({1:700*M+1},{1:697*M+M-1},.004,2304),([697],None))
        self.assertEqual(evaluate({2:700*M},{1:700*M},.003,2304),(None,'membership'))
        self.assertEqual(evaluate({1:700*M},{1:730*M},.026,2304),(None,'span'))
        self.assertEqual(evaluate({1:2304*M+1},{1:1500*M},.003,2304),(None,'private'))
        self.assertEqual(evaluate({},{},.025,2304),([],None))
    def test_both_short(self):
        def point(t,n,private):
            return dict(at=t,available=n,processes={'1':dict(pid=1,private=private)})
        q=bracket([point(.8,9500,600),point(1.05,9375,720)],1.,[599],9400)
        self.assertEqual(q['short_of_both'],96)
        self.assertIsNone(bracket([point(0.,9500,600),point(2.,9375,720)],1.,[599],9400))
    def test_admission(self):
        self.assertEqual(transition(0,[]),('waiting',1))
        self.assertEqual(transition(1,['reserve swing']),('waiting',0))
        self.assertEqual(transition(1,['commit','reserve swing']),('denied',0))
        self.assertEqual(transition(1,['private']),('denied',0))
        self.assertEqual(transition(1,[]),('admitted',2))
        self.assertEqual(transition(0,['paging']),('denied',0))
    def test_proof(self):
        def p(label):return dict(left={'1':690*M},right={'1':693*M},sample={},peers=[690],seconds=.004,cpu_minimum_seconds=.25,
                          state=label,issue=None,bounds=dict(reasons=[]))
        plan=dict(legacy=dict(reasons=['reserve swing']),attempts=[p('waiting'),p('admitted')],status='admitted')
        check=lambda x,q:dict(reasons=[])
        self.assertTrue(verify(plan,Guard(),check))
        plan['attempts'][0]['cpu_minimum_seconds']=.002
        with self.assertRaises(ValueError):verify(plan,Guard(),check)
        plan['attempts'][0]['cpu_minimum_seconds']=.25
        plan['attempts'][0]['peers']=[693]
        with self.assertRaises(ValueError):verify(plan,Guard(),check)
        plan['attempts']=[p('admitted')]
        with self.assertRaises(ValueError):verify(plan,Guard(),check)
if __name__=='__main__':unittest.main()
