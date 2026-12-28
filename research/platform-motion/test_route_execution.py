import unittest
from route_execution import leg, proposed, summaries


def sample(t,floor=None):
    return dict(tick=str(t),age=str(t),version="1",room="2",requested="1",guided="1",predictedTicks="3",
             sampled="262143",held="18",mask="18",proposedMask="18",source="1",target="4",to="7",
             head="a",ground=str(int(floor is not None)),actorReady="1",inputLock="0",movement="1",x=str(t),
             y="2",kills="0",damageTaken="0",ceiling="0",**{"from":str(floor if floor is not None else -1)})


def trace():
    return {0:sample(0,1),1:sample(1),2:sample(2),3:sample(3,4)}


class TestExecution(unittest.TestCase):
    def test_landing_control_excluded(self):
        x=trace();x[3].update(mask="0",proposedMask="-1",age="0",target="5")
        r=leg(x,0)
        self.assertTrue(r["strict"])
        self.assertEqual([r[k]for k in ("delay","status","depart")],[0,"hit",1])

    def test_can_follow_across_form_change(self):
        x=trace();x[1].update(mask="512",requested="0");x[2].update(held="512",head="b");x[3]["head"]="b"
        r=leg(x,0)
        self.assertFalse(r["strict"]or r["same_form"])
        self.assertEqual(r["interruptions"]["different_input"],1)
        self.assertEqual(r["interruptions"]["form_change"],2)
        self.assertEqual(r["status"],"hit")
        self.assertEqual(summaries([r])["complete_same_head"]["n"],0)

    def test_never_credit_later_landing_across_gap(self):
        x=trace();del x[1]
        self.assertEqual(leg(x,0)["status"],"gap")
        x=trace();x[2]["held"]="1"
        self.assertEqual(leg(x,0)["status"],"unverified")
        x=trace();x[2]["room"]="3"
        self.assertEqual(leg(x,0)["status"],"scene")
        x=trace();x[2]["ground"]="1"
        self.assertEqual(leg(x,0)["status"],"no_floor")

    def test_first_touch_stops(self):
        x=trace();x[2]=sample(2,5)
        self.assertEqual(leg(x,0)["status"],"other")
        x[2]=sample(2,1)
        self.assertEqual(leg(x,0)["status"],"returned")
        x[1]=sample(1,4)
        self.assertEqual(leg(x,0)["delay"],-2)

    def test_walk_and_reissue(self):
        x=trace();x[1]=sample(1,1);x[1]["age"]="0"
        self.assertEqual(leg(x,0)["interruptions"]["replacement"],1)
        self.assertFalse(leg(x,0)["strict"])
        self.assertEqual(leg(x,0,1)["status"],"no_departure")
        x[0]["ground"]="0"
        self.assertEqual(leg(x,0)["status"],"unbound")
        x[0]["age"]="1"
        self.assertFalse(proposed(x[0]))

    def test_missing_prediction_and_repair(self):
        x=trace();x[1].update(predictedTicks="4",ceiling="1");x[2].update(predictedTicks="4",proposedMask="-1")
        r=leg(x,0)
        self.assertFalse(r["strict"])
        self.assertEqual(r["revisions"],[[1,4]])
        self.assertEqual(r["ceiling"],[1])
        self.assertEqual(r["delay"],0)
