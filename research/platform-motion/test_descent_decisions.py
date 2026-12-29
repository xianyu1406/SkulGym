import unittest
import struct
import io
from descent_decisions import ROUTE,one_plan,link_ground,branch,ITEM
from joint_binary import motion


def plan(change=2):
    raw=ROUTE.pack(1,1,0,1,41.,change,160,0,1,4,2,5,-1,-1,2,40,1.,2.,1.9,36.,0.)
    return one_plan(io.BytesIO(raw))


class DescentInput(unittest.TestCase):
    def test_plan(self):
        p=plan()
        self.assertEqual(p["duration"],40)
        self.assertEqual(p["action"],2)
        self.assertEqual(p["boost"],-1)
        self.assertAlmostEqual(p["x"],1.9)

    def test_comparable(self):
        d=dict(tick=4,room=1,version=1,old=plan(),new=plan(24),**{"from":1})
        q=link_ground(d,dict(tick=4,room=1,version=1,final=2))
        self.assertTrue(q["key_change"]and q["old_observed"])
        d["old"]["key"]=-2
        self.assertFalse(link_ground(d,dict(tick=4,room=1,version=1,final=2))["aligned"])
        with self.assertRaises(ValueError):link_ground(d,dict(tick=3,room=1,version=1,final=2))

    def test_offered_target(self):
        header=struct.pack("<2iB",4,4,1)
        opt=ITEM.pack(4,2,motion(2,0),1,3,5,0,1.,2.,3.,4.,5.)
        x=branch(io.BytesIO(header+opt*5))
        self.assertEqual(x["selected"]["mask"],24)
        with self.assertRaises(ValueError):branch(io.BytesIO(header+opt*4))
        with self.assertRaises(ValueError):branch(io.BytesIO(struct.pack("<2iB",8,4,1)+opt*5))


if __name__=="__main__":unittest.main()
