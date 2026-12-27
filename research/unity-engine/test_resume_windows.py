import unittest
from resume_windows import counters,classify
class Gate(unittest.TestCase):
    def setUp(self):
        self.row=dict(tick=0,invocations=3,observed=1,gaps=0,net=1,drops=0,errors=0)
        self.hit=dict(tick=0,outer=0,inner=2,order=0,leaf='B',root='A',depth=2,gap=0)
        self.outside=dict(tick=0,outer=-1,inner=-1,depth=0,root='',leaf='',gap=1,order=0)
        self.query=dict(first_recorded_change=0,phase_labels=['Update/ScriptRunDelayedDynamicFrameRate','no further change'])
    def test_inside(self):
        d=counters([self.row],[self.hit],{0},1)
        self.assertTrue(d['valid']);self.assertEqual(d['net_inside'],1)
        self.assertEqual(classify(self.query,[self.hit],[])['kind'],'covered change')
        self.assertEqual(classify(self.query,[],[self.hit])['kind'],'incomplete')
    def test_outside(self):
        d=counters([self.row|dict(observed=0,gaps=1)],[self.outside],{0},1)
        self.assertTrue(d['valid']);self.assertEqual(d['net_inside'],0)
        self.assertEqual(classify(self.query,[self.outside],[])['kind'],'incomplete')
    def test_negative(self):
        d=counters([self.row],[self.hit],set(),1)
        self.assertFalse(d['valid'])
        self.assertFalse(counters([self.row|dict(errors=1)],[self.hit],{0},1)['valid'])
        self.assertFalse(counters([self.row|dict(invocations=0,observed=0)],[],{0},1)['valid'])
        self.assertEqual(classify(dict(first_recorded_change=None),[],[])['kind'],'none')
        with self.assertRaises(ValueError):counters([self.row],[self.hit|dict(outer=5)],{0},1)
if __name__=='__main__':unittest.main()
