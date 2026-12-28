import unittest
from first_exposure import interval,pair_difference
from lift_decisions import measure,verify_row


def evidence(limit=240,stop="window",left=2,contacts=()):
    return dict(source=1,goal=5,through=limit,why_stop=stop,depart=left,via=list(contacts),
                goal_at=next((t for t,v in contacts if v==5),None))


def state(x,platform,ground=True):
    return dict(room="1",head="R",version="4",ground=str(int(ground)),actorReady="1",inputLock="0",sampled="262143",
        mask="2",held="2",requested="1",to="5",ceiling="0",damageTaken="0",kills="0",proposedMask="2",
        tick=str(x),**{"from":str(platform)})


def bid():
    return dict(tick="0",start="1",goal="5",changed="1",proposal="3",base="2",effective="3",samples="1",local="0",pad="2")


class TrialTest(unittest.TestCase):
    def test_initial_goal_not_alternate(self):
        rows={0:state(0,1),1:state(1,-1,False),2:state(2,3),3:state(3,1),4:state(4,5)}
        z=measure(rows,bid())
        self.assertTrue(z["direct"])
        self.assertIsNone(z["returned"])
        out=interval(z)
        self.assertEqual(out["returned"],3)
        self.assertEqual(out["bounds"],[4,4])
        self.assertTrue(out["goal_arrived"])

    def test_censorship_does_not_imply_success_or_failure(self):
        self.assertEqual(interval(evidence(20,"missing"))["bounds"],[21,240])
        self.assertEqual(interval(evidence(0,"missing",None))["bounds"],[1,240])
        self.assertEqual(interval(evidence(1,"unknown_ground",None))["bounds"],[1,240])
        self.assertEqual(interval(evidence(20,"unavailable"))["disposition"],"unknown")
        self.assertEqual(interval(evidence(left=None))["disposition"],"stayed")
        self.assertEqual(interval(evidence())["disposition"],"did_not_reach")
        a=interval(evidence(40,"missing",2,[(23,5),(39,1)]))
        self.assertIsNone(a["returned"])
        self.assertEqual(a["disposition"],"arrived_without_return")
        self.assertEqual(a["bounds"],[23,23])

    def test_first_departure_and_preemption(self):
        rows={0:state(0,1),1:state(1,1),2:state(2,1)}
        rows[1]["held"]="1"
        q=measure(rows,bid())
        self.assertIsNone(q["depart"])
        self.assertEqual(interval(q)["bounds"],[1,240])

    def test_interval_rejects_contradictions(self):
        for e in (evidence(10,"missing",2,[(12,5)]),evidence(8,"missing",5,[(2,3)]),
                  evidence(240,"window",None,[(25,1)]),evidence(241),evidence(6,"missing",3,[(5,1),(4,2)])):
            self.assertRaises(ValueError,interval,e)

    def test_pair_direction_and_no_filling(self):
        a=dict(mode="apply",first=dict(window=dict(bounds=[10,240])))
        b=dict(mode="observe",first=dict(window=dict(bounds=[20,20])))
        self.assertEqual(pair_difference(a,b),[-10,220])
        self.assertEqual(pair_difference(b,a),[-10,220])
        self.assertRaises(ValueError,pair_difference,a,a)
        self.assertRaises(ValueError,pair_difference,a,dict(b,first=None))
        self.assertRaises(ValueError,pair_difference,a,dict(b,first=dict(window=dict(bounds=[10,1]))))

    def test_observer_cannot_apply(self):
        v=dict(bid(),room="1",version="4",start="1",goal="5",goalX="2",actor="R",
            inspected="1",exposed="1",target="5",speed=".3",shift=".3",leftCost="0",centerCost="4",rightCost="5",
            penalty="4",accepted="1",match="1",applied="1",steps="90",shots="2",micros="3")
        obs=dict(state(0,1),choice="3",goalX="2")
        verify_row(v,obs,True)
        self.assertRaises(ValueError,verify_row,v,obs,False)
        for field,x in (("penalty","5"),("match","0"),("steps","90001"),("start","9"),("changed","0")):
            self.assertRaises(ValueError,verify_row,dict(v,**{field:x}),obs,True)


if __name__=="__main__":
    unittest.main()
