import io
import unittest

from route_budget import (prefix, compare, effective, decode_arm, ARM)


def reference():
    arm=dict(legs=[dict(action=1,departure=1.,aim=3.,delay=0,target=2,ticks=38,second=-1,boost=-1)],limit=0,key=2,
          total_work=100,work=100,score=1.,complete=True)
    second=dict(arm,legs=[dict(arm["legs"][0],departure=.2)])
    return dict(t=10,room=1,version=2,start=1,demand=4,gx=6.,walk=.1,arms=[arm,arm,second])


def history():
    return {k:dict(head="A",room="1",version="2",held="2",mask="2",ground="1",actorReady="1",
       inputLock="0",sampled="262143",evade="0",battleActor="5",goalX="6",width=".4",height="1",x=str(.1*(k-10)),
       requested="1",to="4",left="0",right="0",**{"from":"1"}) for k in range(10,50)}


class Tests(unittest.TestCase):
    def test_within_approach(self):
        result=prefix(reference(),history(),90)
        self.assertEqual(result["change"],12)
        self.assertEqual((result["prior"],result["proposed"]),(2,18))
        self.assertEqual(result["duration"],3)
        self.assertEqual(prefix(reference(),history(),12)["why"],"recomputed")

    def test_never_after_a_break(self):
        for attr,val,label in (("inputLock","1","state"),("x","1.2","control"),
                               ("mask","1","control"),("held","0","readback"),("ground","0","off_origin"),
                               ("head","B","context"),("to","3","different_goal"),("battleActor","0","actor")):
            g=history()
            g[11][attr]=val
            q=prefix(reference(),g,90)
            self.assertIsNone(q["change"])
            self.assertEqual(q["why"],label)

    def test_sample_ends_on_takeoff(self):
        x=reference()
        x["arms"][2]["legs"][0]["departure"]=1.
        grid=history()
        grid[20]["mask"]="18"
        self.assertEqual(prefix(x,grid,99)["why"],"both_take_off")
        grid[20]["mask"]="2"
        self.assertEqual(prefix(x,grid,99)["why"],"control")
        grid=history()
        for p in grid.values():p["x"]=".01"
        self.assertEqual(prefix(x,grid,99)["why"],"refresh")

    def test_same_cost_different_motion(self):
        p,q=reference()["arms"][::2]
        result=compare(p,q)
        self.assertTrue(result["first"])
        self.assertFalse(result["different_key"])
        self.assertFalse(result["chain"])
        self.assertEqual(result["score_change"],0.)
        lost=compare(p,dict(q,legs=[],complete=False,score=None,key=-1))
        self.assertTrue(lost["removed"]and lost["lost"])
        self.assertIsNone(lost["score_change"])

    def test_motion_cost_reservation(self):
        fields=[2,18000,-1,0,0,1,float('inf'),0,3]+[0]*10
        x=decode_arm(io.BytesIO(ARM.pack(*fields)),2,1000)
        self.assertIsNone(x["score"])
        fields[1]=18001
        with self.assertRaises(ValueError):
            decode_arm(io.BytesIO(ARM.pack(*fields)),2,1000)
        fields[1]=32;fields[12]=101
        with self.assertRaises(ValueError):
            decode_arm(io.BytesIO(ARM.pack(*fields)),2,1000)

    def test_uncertain_wall(self):
        data=reference()
        r=history()[10]
        self.assertEqual(effective(data["arms"][0]["legs"][0],dict(r,right="1"),.1),("wall",-1))


if __name__=="__main__":
    unittest.main()
