import unittest
from sampled_trajectories import collect,compare,tape,compare_set


class ProjectionTest(unittest.TestCase):
    def trial(self,values,controls=(0,16,0,2)):
        data=({"frame":t,"held":controls[t-1] if t else 0,"sampled":262143,"x":x}for t,x in values)
        return {"actions":list(controls),"states":collect(data,controls,{"positions":["x"]})}

    def test_uses_precommand_state(self):
        a=self.trial([(0,1),(2,2),(3,8)])
        b=self.trial([(0,1),(2,4),(3,0)],(0,16,1,2))
        m=compare(a,b,{"positions":["x"]})
        self.assertEqual(m["prefix"],2)
        self.assertEqual(m["groups"]["positions"]["first"],2)
        self.assertEqual(m["observed_both"],2)
        self.assertEqual(m["unobserved_pair"],1)
        self.assertFalse(m["strict_trace_match"])

    def test_neither_alignment_nor_horizon_is_filled(self):
        a=self.trial([(0,1),(2,2)])
        b=self.trial([(0,1),(1,4)])
        q=compare(a,b,{"p":["x"]})
        self.assertTrue(q["same_commands"])
        self.assertTrue(q["same_projected_samples"])
        self.assertFalse(q["strict_trace_match"])
        z=compare(a,self.trial([(0,1)],(0,)),{"p":["x"]})
        self.assertIsNone(z["first_change"])
        self.assertFalse(z["same_commands"])
        self.assertEqual(z["prefix"],1)

    def test_initial_disagreement(self):
        a=self.trial([(0,1),(2,3)])
        b=self.trial([(0,1),(2,6)],(1,16,0,2))
        q=compare(a,b,{"p":["x"]})
        self.assertEqual(q["first_change"],0)
        self.assertEqual(q["frames_in_scope"],1)
        self.assertTrue(q["same_projected_samples"])

    def test_gaps_and_errors(self):
        for states in ([],[(1,1)],[(0,1),(0,2)],[(0,float("nan"))],[(0,1),(4,2)]):
            self.assertRaises(ValueError,self.trial,states)
        self.assertRaises(ValueError,collect,[{"frame":0}],(1,),{"x":["hp"]})
        self.assertRaises(ValueError,collect,[{"frame":0,"x":1},{"frame":1,"held":0,"sampled":262143,"x":1}],(1,1),{"x":["x"]})
        self.assertRaises(ValueError,compare_set,[("a",True,{}),("a",False,{})])

    def test_bad_controls(self):
        for x in (b"",b"123",b"\3\0\0\0",b"\0\0\4\0"):
            self.assertRaises(ValueError,tape,x)


if __name__=="__main__":
    unittest.main()
