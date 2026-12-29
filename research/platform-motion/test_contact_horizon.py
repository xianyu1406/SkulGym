import unittest
from contact_horizon import Paths, ranks, outcome, summarize

def scene():
    x=Paths(3)
    x.surfaces={0:0,1:0,2:0}
    # Reaching the far end of a platform slightly later can save a long walk.
    x.add(0,1,0,1,1)
    x.add(0,1,0,16,4)
    x.add(1,2,16,18,3)
    return x

def opponent(k,platform,position,price):
    return dict(actor=str(k),last="1",value=str(price),gapX=str(abs(position)),gapY="0",px="0",x=str(position),
                hidden="0",hp="3",to=str(platform),**{"from":"0"})
def track():
    return [dict(room=1,valid=1,actor=1,mask=2,held=2,sampled=262143,
        fought=1,hp=3,taken=0)for _ in range(6)]


class TestContact(unittest.TestCase):
    def test_landing_coordinate(self):
        graph=scene()
        self.assertEqual(graph.expand(0,0,1)[2],[(18,7)])
        graph.add(2,1,18,16,1)
        self.assertEqual(graph.expand(0,0,1)[2],[(18,7)])

    def test_causal_start(self):
        rows=[opponent(1,0,13,1),opponent(2,2,18,9)]
        self.assertFalse(ranks(rows,1,scene(),2,1)["covered"])
        result=ranks(rows,1,scene(),3,1)
        self.assertEqual(result["pick"]["terrain"],1)
        self.assertEqual(result["pick"]["distance"],0)
        self.assertEqual(result["pick"]["recorded"],0)

    def test_unsupported(self):
        rows=[opponent(1,0,15,4),opponent(2,8,2,5)]
        r=ranks(rows,1,scene(),4,1)
        self.assertFalse(r["covered"])
        self.assertEqual((r["pick"]["terrain"],r["pick"]["adjusted"]),(0,0))

    def test_unavailable_not_miss(self):
        frames=track();frames[3]["held"]=0
        r=outcome(frames,{2:[(1,1.)]},0,[{"token":1}])
        self.assertEqual((r["age"],r["status"],r["victims"]),(2,"missing",[]))

    def test_tie_and_late_activity(self):
        frames=track()
        observed=outcome(frames,{0:[(8,9)],1:[(2,9),(1,1)],4:[(1,1)]},0,[{"token":1},{"token":2}],3)
        self.assertEqual((observed["victims"],observed["time"],observed["output"]),([1,2],2,19))
        frames[2]["room"]=3
        x=outcome(frames,{0:[(1,8)]},0,[{"token":1}])
        self.assertEqual((x["status"],x["time"]),("changed",1))

    def test_zero_exposure(self):
        self.assertEqual(summarize([])["single"],0)
        self.assertRaises(ValueError,scene().add,0,2,1,0,-1)
