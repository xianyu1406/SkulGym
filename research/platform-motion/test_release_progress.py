import unittest
from release_progress import milestones
from jump_witness import LAUNCH


def model():
    data=[]
    for i,(x,floor) in enumerate([(0,0),(0,0),(0,-1),(1,1),(2,1),(3,2),(4,2)]):
        p=dict(x=x,y=2.,floor=floor,actor=7,fight=True,room=1,version=2,player=18,form="a",epoch=4,
          key=24 if i==1 else 0,held=24 if i==2 else 0,meta=513+int(floor>=0)*2,body_live=True,
          locked=False,sampled=262143,taken=float(i),width=.3)
        p.update(dict.fromkeys(LAUNCH,0))
        if i>=2:p["drop"]=1
        data.append(p)
    return data,{t:dict(requested="1",to="2")for t in range(len(data))}


class ReleasedPath(unittest.TestCase):
    def test_separate_first_and_last(self):
        v=milestones(*model(),0,0,1,2,4.)
        self.assertEqual(v["stop"],"record_end")
        self.assertEqual({k:v["seen"][k]["at"]for k in ("new_press","first_drop","airborne","contact","first_target","final_support","near")},
            dict(new_press=1,first_drop=2,airborne=2,contact=3,first_target=3,final_support=5,near=6))
        self.assertEqual(v["seen"]["final_support"]["walk"],3.)
        self.assertEqual(v["seen"]["near"]["harm"],6.)

    def test_air_over_support_is_not_touchdown(self):
        a,b=model();a[2]["floor"]=1
        v=milestones(a,b,0,0,1,2,4.)
        self.assertEqual(v["seen"]["contact"]["at"],3)

    def test_identity_change_stops_factual_credit(self):
        a,b=model();a[4]["version"]=3
        v=milestones(a,b,0,0,1,2,4.)
        self.assertEqual(v["stop"],"changed")
        self.assertNotIn("final_support",v["seen"])

    def test_changed_goal(self):
        a,b=model();b[4]["to"]="1"
        v=milestones(a,b,0,0,1,2,4.)
        self.assertIn("final_support",v["seen"])
        self.assertNotIn("final_support",v["prior"])

    def test_control_readback(self):
        a,b=model();a[2]["held"]=1
        v=milestones(a,b,0,0,1,2,4.)
        self.assertEqual(v["stop"],"readback")
        self.assertNotIn("first_drop",v["seen"])


if __name__=="__main__":
    unittest.main()
