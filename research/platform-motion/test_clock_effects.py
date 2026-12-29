import unittest
from clock_effects import actions, delays, aggregate, common, landmarks


def controls(n=14):
    return [dict(at=str(10*i),hz="1000",focus="83",room="3",name="target",dealt="2",
                 taken="3",reason="request") for i in range(n)]


def receipt(now=8):
    return dict(t=now, room=3, object=83, status="called", paid=2)


def request(t, prior=2):
    return dict(t=t,room=3,target=83,choices={"extra":.13},released=False,prior=prior)


def evidence(now=8):
    return dict(original="called",t=now,room=3,object=83,channel="tap",entire=True,pressed=1,release=True,
               bound="complete",changes={"gold":[[now+1,4,2]]},calls=[[now,"press"]],next_press=11,
               inventory={"first_missing":9,"samples":1,"first_new":None})


class TestEffects(unittest.TestCase):
    def test_activated(self):
        item=dict(receipt(),confirmed=True,kind="item",deal={"paid":2})
        timed=dict(accepted=[8],eligible=[dict(request(8),released=True)])
        seen=actions(timed,[evidence()],[item],controls())
        result=aggregate(seen,[])
        self.assertEqual(result["short"],1)
        self.assertEqual(result["payment"],2)
        self.assertEqual(seen[0]["effects"]["gold"],1)
        with self.assertRaises(ValueError):
            actions(timed,[evidence(7)],[item],controls())

    def test_held_and_incomplete(self):
        item=dict(receipt(),confirmed=True,kind="item",deal=None)
        for edit in (dict(channel="hold"),dict(entire=False)):
            data=actions(dict(accepted=[],eligible=[]),[dict(evidence(),**edit)],[item],controls())
            self.assertFalse(data[0]["include"])
        self.assertEqual(aggregate([],[])["long"],0)

    def test_two_requests_one_action(self):
        test=dict(eligible=[request(4),request(5)],offered=1)
        c=controls()
        c[6]["focus"]="0"
        out=delays(test,[receipt()],c)
        self.assertEqual(len(out),1)
        self.assertEqual(out[0]["waited"],2)
        self.assertEqual(out[0]["disposition"],"same")
        self.assertEqual(out[0]["first_change"],6)
        self.assertAlmostEqual(out[0]["seconds"],.04)
        self.assertEqual(aggregate([],out)["approach"]["total"],4)
        with self.assertRaises(ValueError):
            delays(dict(eligible=[request(4),request(6,prior=5)],offered=2),[receipt()],c)

    def test_stop_on_changes(self):
        w=dict(eligible=[request(4)],offered=1)
        r=controls()
        self.assertEqual(delays(w,[],r)[0]["disposition"],"end")
        self.assertEqual(delays(w,[dict(receipt(),object=5)],r)[0]["disposition"],"changed")
        r[6]["room"]="4"
        trace=delays(w,[dict(receipt(),room=4)],r)[0]
        self.assertEqual(trace["disposition"],"room")
        self.assertIsNone(trace["controls"])
        self.assertEqual(trace["observed"],1)

    def test_equal_length_is_not_matching_rooms(self):
        q=dict(rooms=[dict(entered=0,confirmed_transition=True,next_room=4),
                      dict(entered=4,confirmed_transition=False,chapter="a",map="b")])
        ar=landmarks(q,controls())
        other=[dict(ar[0],destination="c")]
        compare=common([dict(mode="a",waypoints=ar),dict(mode="b",waypoints=other)])
        self.assertEqual(compare["difference"],1)
        self.assertEqual(compare["confirmed"],1)
        self.assertAlmostEqual(ar[0]["first_gap_seconds"],.04)
        self.assertEqual(common([dict(waypoints=[]),dict(waypoints=ar)]),{"confirmed":0})


if __name__=="__main__":
    unittest.main()
