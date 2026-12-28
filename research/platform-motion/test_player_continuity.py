import unittest
from player_continuity import follow,analyze
from test_first_exposure import state,bid
from first_exposure import interval
from lift_decisions import measure


class ContinuityTests(unittest.TestCase):
    def trace(self):
        a={0:state(0,1),1:state(1,-1,False),2:state(2,3),3:state(3,-1,False),4:state(4,5)}
        a[3]["head"]=a[4]["head"]="B"
        t=measure(a,bid())
        t["window"]=interval(t)
        return a,t

    def test_linked_swap(self):
        states,event=self.trace()
        q=analyze(states,event)
        self.assertEqual(q["same"]["window"]["bounds"],[3,240])
        self.assertEqual(q["player"]["window"]["bounds"],[4,4])
        self.assertEqual(q["player"]["changes"],[[3,"R","B"]])
        self.assertTrue(q["player"]["before_retarget"])

    def test_never_infer_from_proximity(self):
        states,event=self.trace()
        states[4]["ground"]="0"
        q=analyze(states,event)
        self.assertIsNone(q["player"]["goal_at"])
        self.assertEqual(q["player"]["window"]["bounds"],[5,240])

    def test_breaks(self):
        for k,v in (("held","1"),("inputLock","1"),("actorReady","0"),("room","9"),("version","2"),("sampled","0"),("head","")):
            states,event=self.trace()
            states[3][k]=v
            with self.subTest(k=k):
                q=analyze(states,event)
                self.assertEqual(q["player"]["window"]["bounds"],[3,240])
        states,event=self.trace()
        states[3]["ground"]="1"
        q=analyze(states,event)
        self.assertEqual(q["player"]["window"]["bounds"],[3,240])

    def test_retarget_and_tampering(self):
        states,event=self.trace()
        states[3]["to"]="6"
        q=analyze(states,event)
        self.assertFalse(q["player"]["before_retarget"])
        event["via"]=[]
        self.assertRaises(ValueError,analyze,states,event)


if __name__=="__main__":
    unittest.main()
