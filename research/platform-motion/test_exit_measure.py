import struct,unittest
from exit_measure import comparisons,gate_evidence
class ExitEvidence(unittest.TestCase):
    def setUp(self):
        self.s=dict(frame=0,interacting=-2,objectIds=[-2],objects=[1,2,1,1,1,1],x=2,y=3,why='walk')
        self.tape=struct.pack('<I',2048)
        self.keys={0:dict(mask='2048'),1:dict(sampled='262143',held='2048')}
    def test_acknowledgement(self):
        r=gate_evidence(self.s,self.tape,self.keys)
        self.assertTrue(r['confirmed'])
        self.assertEqual(r['pos'],(3,5))
        self.keys[1]['held']='0'
        self.assertFalse(gate_evidence(self.s,self.tape,self.keys)['confirmed'])
        del self.keys[1]
        self.assertFalse(gate_evidence(self.s,self.tape,self.keys)['confirmed'])
        self.assertIsNone(gate_evidence(dict(self.s,interacting=0),self.tape,self.keys))
    def test_gate_is_not_a_transition(self):
        x=dict(source='a',seed=1,rooms=[dict(room=1,chapter='opening',shape='abc',confirmed_transition=False)])
        self.assertIsNone(comparisons(x,x)[0]['exit_times'])
        with self.assertRaises(ValueError):comparisons(x,dict(x,seed=3))
        self.assertEqual(comparisons(x,dict(x,rooms=[dict(x['rooms'][0],shape='def')])),[])
if __name__=='__main__':unittest.main()
