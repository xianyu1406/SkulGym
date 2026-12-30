import unittest
from airborne_repair import (aggregate,condition,controls,cut,enumerate_episodes)


def series():
    q={k:dict(t=k,room=1,version=5,mask=2,held=2,sampled=262143,source=1,target=2,to=3,
            age=k,movement=1,ceiling=0,guided=1,dash=1,evade=0,air=0,
            actorReady=1,inputLock=0,ground=int(k in (0,10)),requested=1,planStage=0,facing=1,
            damageTaken=0,x=.2*k,y=1.,width=.3,height=1.,vx=5.,vy=2.,error=.1,dt=.016,
            head="form",actor=8,action="",output=1.,available=dict(evading=False,ready=True),
            observed=dict(block=False,bound=False,ignore=False,valid=True,seen=True,capacity=True),
            additional=dict(capacity=1,used=0,buttons=1),**{"from":1 if k==0 else 2 if k==10 else -1})
       for k in range(11)}
    q[2]["planStage"]=3
    q[4]["planStage"]=4
    return q


class Assessment(unittest.TestCase):
    def test_observed_earliest_failure(self):
        q=series();q[6]["planStage"]=4
        p=enumerate_episodes(q,11)
        self.assertEqual(p["counts"]["repeated4"],1)
        self.assertEqual(p["counts"]["raw4"],2)
        self.assertEqual(len(p["events"]),1)
        x=p["events"][0]
        self.assertEqual(x["result"],"edge")
        self.assertEqual(x["available"],6)
        self.assertTrue(x["can"]["possible_dash"])
        self.assertTrue(x["can"]["next_jump"])

    def test_handoff_or_partial_episode(self):
        q=series()
        del q[0]
        sample=enumerate_episodes(q,11)
        self.assertIsNone(sample["events"][0]["start"])
        self.assertEqual(aggregate([dict(tag="a",projection=sample)])["controlled"]["n"],0)
        del q[5]
        self.assertEqual(len(enumerate_episodes(q,11)["events"]),1)

    def test_signal_not_assumed_available(self):
        q=series()[4]
        self.assertEqual(condition(dict(q,observed=None)),"no_native")
        self.assertEqual(condition(dict(q,mask=64)),"other_input")
        self.assertEqual(condition(dict(q,requested=0)),"no_destination")
        self.assertEqual(condition(dict(q,evade=1)),"evading")
        q["observed"]["block"]=True
        self.assertEqual(condition(q),"restricted")
        self.assertFalse(controls(q)["possible_dash"])

    def test_cut(self):
        a,b=list(series().values())[:2]
        for k,t,reason in (("room",9,"scene"),("version",9,"scene"),("head","other","changed"),
                           ("held",4,"input"),("sampled",1,"input"),("inputLock",1,"inactive")):
            self.assertEqual(cut(a,dict(b,**{k:t})),reason)
        self.assertEqual(cut(None,b),"missing")

    def test_action_window(self):
        q=series()
        q[7]["mask"]=18;q[8]["held"]=18
        q[10]["from"]=1
        q[7]["to"]=8
        r=enumerate_episodes(q,11)["events"][0]
        self.assertEqual(r["result"],"returned")
        self.assertEqual(r["available"],3)
        self.assertEqual(r["changed"],3)
        self.assertEqual(r["incomes"]["jump"],1)

    def test_censored_not_arrival(self):
        q=series();q[10]["ground"]=0
        r=enumerate_episodes(q,11)["events"][0]
        self.assertEqual(r["result"],"unknown")
        self.assertFalse(r["seen"])
        self.assertEqual(r["cause"],"end")
        q[4]["planStage"]=3
        a=aggregate([dict(tag="x",projection=enumerate_episodes(q,11))])
        self.assertEqual(a["successful"]["n"],1)
        self.assertEqual(a["controlled"]["n"],0)


if __name__=="__main__":
    unittest.main()
