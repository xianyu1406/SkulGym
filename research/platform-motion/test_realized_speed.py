import unittest
from realized_speed import (window,assess_step,measures,match,summary,trace)
from jump_witness import SIGNALS


def frame(i):
    flags=(1<<SIGNALS.index("seen"))|(1<<SIGNALS.index("ground") if i==0 else 0)
    return dict(t=i,meta=flags,key=18 if not i else 2,held=2 if i!=1 else 18,room=4,
                epoch=30,player=12,ground_jump=int(i>0),air_jump=0,drop=0,unclassified=0)


def state(i):
    return dict(room="4",version="1",head="unit",x=str(i*.1),vy="0",vx="6",actorReady="1",
                action="Jump",evade="0",ceiling="0",damageTaken="0",left="0",right="0",dt=str(1/60),
                inputLock="0",held=str(18 if i==1 else 2),sampled="262143",**{"from":"2"})


def dataset():
    records=[dict(tick=0,start=2,room=4,version=1,air=.1,walk=.1)]
    calls={0:dict(age=0,op=1,source=2,target=3,after=18)}
    plan=dict(t=0,start=2,version=1,walk=.1,measured=dict(first=False),
              arms=[dict(legs=[dict(action=1,target=3)])])
    return records,{k:state(k)for k in range(26)},[frame(k)for k in range(26)],calls,[plan]


class Realized(unittest.TestCase):
    def test_commanded_and_read(self):
        data=dataset()
        q=match(*data)[0]
        self.assertEqual(q["reason"],"launched")
        result=trace(q,data[1],data[2])
        self.assertEqual(result["count"],25)
        self.assertAlmostEqual(result["windows"]["12"]["ratio"],1.)
        self.assertEqual(result["windows"]["24"]["scope"],"clean")
        data[2][1]["ground_jump"]=0
        self.assertEqual(match(*data)[0]["reason"],"not_confirmed")

    def test_failed_binding(self):
        data=dataset()
        data[2][1]["held"]=2
        self.assertEqual(match(*data)[0]["reason"],"unavailable")
        data[3][0]["target"]=4
        self.assertEqual(match(*data)[0]["reason"],"different_order")
        data[3].clear()
        self.assertEqual(match(*data)[0]["reason"],"no_attempt_before_refresh")

    def test_unobservable_start(self):
        data=dataset()
        q=match(*data)[0]
        del data[1][10]
        result=trace(q,data[1],data[2])
        self.assertEqual(result["windows"]["12"]["scope"],"short")
        self.assertEqual(result["windows"]["6"]["scope"],"clean")

    def test_direction_and_speed(self):
        a,b=state(1),state(2)
        b["x"]=".19"
        step=assess_step(a,b,frame(1),frame(2),2,.1,1)
        low=window([step]*12,12,1)
        self.assertEqual(low["scope"],"clean")
        self.assertAlmostEqual(low["ratio"],.9)
        self.assertEqual(measures([low])["sustained_lower"],1)
        b.update(x="-.1",left="1",damageTaken="1")
        other=assess_step(a,b,frame(1),frame(2),2,.1,1)
        q=window([other]+[step]*11,12,1)
        self.assertEqual(q["scope"],"mixed")
        self.assertEqual(q["reversed"],1)
        self.assertIn("hurt",q["flags"])
        self.assertIn("wall",q["flags"])
        self.assertEqual(window([],12,0)["scope"],"no_heading")

    def test_zero_and_label(self):
        self.assertEqual(summary([])["all"]["n"],0)
        self.assertEqual(measures([]),{"n":0})
        data=dataset()
        data[2][0]["key"]=2
        self.assertEqual(match(*data)[0]["reason"],"overridden_or_held")


if __name__=="__main__":
    unittest.main()
