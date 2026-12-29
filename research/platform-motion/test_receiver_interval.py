import unittest

from receiver_interval import gates, replay, join, counts
from action_outcomes import f32


def state(i, room=1):
    return {"tick":str(i), "room":str(room)}


def request(t, now, last, former, active=True):
    return dict(tick=t, clock=now, last=last, previous=0, former=former,
                delta=f32(f32(now)-f32(former)), logic="0", wall=str(int(not active)), fire=str(int(active)))


class Interval(unittest.TestCase):
    def test_no_early_input(self):
        self.assertFalse(gates(.208,0,True)["short"])
        self.assertFalse(gates(.205,0,True,.002)["short"])
        self.assertTrue(gates(.209,0,True)["original"])
        self.assertFalse(gates(20,15,False,18)["full"])
        self.assertTrue(gates(.25,0,True,.05)["short"])
        self.assertFalse(gates(.25,0,True,.05)["full"])
        self.assertFalse(gates(.25,0,True,.051)["short"])

    def test_float_rounding(self):
        delta = gates(1000.25,1000.0,True,1000.05)
        self.assertEqual(delta["extra"],f32(1000.25)-f32(1000.05))
        for x in (float("nan"), -.001, .301, 0):
            with self.assertRaises(ValueError):
                gates(.30,0,True,x)

    def test_no_post_action_leakage(self):
        rows = [request(1,2,-40,-60), request(30,2.25,1,2)]
        states = [state(i) for i in range(31)]
        a = replay(rows,states,{1:(1,5,2.049)}, "observe")
        b = replay(rows,states,{1:(1,5,2.049),30:(1,6,2.50)}, "observe")
        self.assertEqual(a,b)
        self.assertEqual(a[1][30]["target"],5)
        self.assertTrue(a[1][30]["decision"]["short"])
        self.assertFalse(a[1][30]["decision"]["full"])
        states[30]=state(30,2)
        c=replay(rows,states,{1:(1,5,2.049)}, "observe")
        self.assertIsNone(c[1][30]["target"])

    def test_applied_requires_exact_log(self):
        states = [state(i) for i in range(33)]
        rows = [request(1,2,-40,-60), request(30,2.25,1,2.049,False),
                request(31,2.252,1,2.049,False), request(32,2.260,1,2.049)]
        marks = {1:(1,5,f32(2.049))}
        w,k = replay(rows, states, marks, "apply")
        self.assertEqual(sorted(k),[1,32])
        self.assertEqual(counts([dict(tag="a",requests=w,events=[],unmapped=[])])["proposals"]["full"],
                         dict(blocked=2,sources=1,applied=2))
        with self.assertRaises(ValueError):
            replay(rows, states, marks, "observe")

    def test_missing_delivery_kept(self):
        states = [state(k) for k in range(37)]
        rows = [request(1,1,-40,-60),request(20,1.21,1,1)]
        w,k = replay(rows, states, {1:(1,44,f32(1.02))}, "observe")
        e = dict(entire=True,t=20,calls=[],object=11,kind="receiver",channel="tap",original="not_observed")
        out,missing = join([e,dict(e,t=35,channel="hold")],k)
        self.assertEqual(missing,[1])
        stat=counts([dict(tag="case",requests=w,events=out,unmapped=missing)])
        self.assertEqual(stat["absent"]["blocked"],{"full":1,"short":1})
        self.assertEqual(stat["known"]["n"],1)
        self.assertEqual(stat["holds"],1)
        self.assertEqual(counts([])["absent"]["n"],0)
        with self.assertRaises(ValueError):
            join([dict(e,entire=False)],k)


if __name__ == "__main__":
    unittest.main()
