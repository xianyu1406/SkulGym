import unittest
from timed_receipts import Contract, Stream, run


def setup(precision="double"):
    return Contract("arbitrary simulation units",precision,2,10,6,-30,6)


def event(clock=7, target=8):
    return [["time.start",0,1],["down.in",target,None],["down.out",target,None],["time.accept",0,clock]]


def begin(kind="short",temp=None):
    stream=Stream(setup(),kind)
    stream.enter(0,1,8,0,True)
    assert stream.request(0,-3,False)[4]
    stream.leave(5,True,temp if temp is not None else event())
    return stream


def query(q, room=1, sampled=True, key=5, now=13):
    q.enter(1,room,0,key,sampled)
    q.leave(0,False,[])
    q.enter(2,room,9,0,True)
    return q.request(now,0,False)


class TestTime(unittest.TestCase):
    def test_clock_units(self):
        for p in ("double","single","integer"):
            for mode in ("baseline","full","short"):
                q=Stream(setup(p),mode)
                q.enter(0,1,8,0,True)
                q.request(0,-5,False)
                q.leave(5,True,event())
                s=query(q)
                self.assertEqual(s[1:4],(True,False,True))
                self.assertEqual(s[4],mode!="full")
                self.assertEqual(s[5:7],(0,8))
        with self.assertRaises(ValueError):
            setup("integer").quantize(6.2)
        with self.assertRaises(ValueError):
            setup("unknown")
        with self.assertRaises(ValueError):
            Contract("", "double",0,2,3,0,60)

    def test_wrong_game_action(self):
        for q in (query(begin(),sampled=False),query(begin(),key=4),query(begin(),room=2),
                  query(begin(temp=[])),query(begin(temp=event(target=3)))):
            self.assertEqual(q[5],-1)
            self.assertEqual(q[1:4],(True,True,True))

    def test_release_does_not_confirm_press(self):
        q=begin(temp=[["up.in",8,None],["up.out",8,None],["time.accept",0,8]])
        self.assertEqual(query(q)[5],-1)
        q=begin(temp=[["time.accept",0,6],["down.in",8,None],["down.out",8,None]])
        self.assertEqual(query(q)[5],-1)

    def test_clock_failure(self):
        for stamp in (5,float("inf"),float("nan")):
            with self.assertRaises(ValueError):
                query(begin(),now=stamp)
        with self.assertRaises(ValueError):
            begin(temp=[["down.out",4,None]])
        with self.assertRaises(ValueError):
            begin(temp=[["down.in",4,None]])
        with self.assertRaises(ValueError):
            begin().enter(3,0,8,0,True)

    def test_rounding(self):
        a=Contract("seconds","single",1,.209,.2,-60.,60)
        self.assertNotEqual(a.quantize(1000.05),1000.05)
        self.assertEqual(a.quantize(a.quantize(1.1)),a.quantize(1.1))

    def test_trial(self):
        frames=[[0,1,8,0,True,[[0,-8,False]],1,True,event()],
                [1,1,9,1,True,[],0,False,[]],
                [2,1,9,0,True,[[11,0,False]],0,False,[]],
                [3,1,9,0,True,[[15,0,False]],1,True,[]],
                [4,1,9,1,True,[],0,False,[["up.in",9,None],["up.out",9,None]]]]
        v=run(frames,setup(),"short")
        self.assertEqual(v["repeated"],1)
        self.assertEqual(v["counts"],{"received":2})
        self.assertEqual(v["edges"][1][-1],["up"])
        frames[-1][-1]=[]
        z=run(frames,setup(),"short")
        self.assertEqual(v["requests"],z["requests"])
        self.assertEqual(z["counts"]["missing"],1)
        self.assertEqual(run(frames[:-1],setup(),"short")["counts"]["unread"],1)

    def test_room_boundary_and_other_object(self):
        frames=[[0,1,8,0,True,[],1,True,event(target=9)],
                [1,2,8,1,True,[],0,False,[["up.in",8,None],["up.out",8,None]]]]
        v=run(frames,setup(),"baseline")
        self.assertEqual(v["outside"],[0])
        self.assertEqual(v["counts"],{"other":1})
        frames[1][6]=1
        with self.assertRaises(ValueError):
            run(frames,setup(),"short")


if __name__=="__main__":
    unittest.main()
