import unittest
import numpy as np
from optional_journeys import offer, price_each, grouped, receipt


def sample():
    s=dict(x=5.,y=0.,frame=5,room=2,map="room",objectIds=[-5,7],stock=["Heal|10",""],prices=[0,0],
           objectNames=["Potion/x","Gate/x"],objects=[-5.,0,1,1,0,0,20.,0.,1,0,0,1])
    now=dict(room=2,focus=0,clear=True,enemies=0,live=True,hp=99,max_hp=100,
             x=5.,y=0.,walking=True,taken=10.)
    return s,now


class OptionalRecovery(unittest.TestCase):
    def test_gain_and_inactive_exit(self):
        snap,r=sample()
        v,why=offer(r,5,snap,"room")
        self.assertEqual(v["gain"],1)
        self.assertFalse(v["open"])
        self.assertEqual(why,"eligible")
        price_each([v],np.ones(6)*.05,"reference")
        self.assertAlmostEqual(v["reference"]["detour"],8)
        self.assertTrue(v["reference"]["defer"])

    def test_missing_or_stale_never_used(self):
        snap,r=sample()
        for t,z,p in ((4,r,snap),(66,r,snap),(5,dict(r,enemies=3),snap),
                      (5,r,None),(5,dict(r,focus=77),snap),(5,r,dict(snap,prices=[5,0]))):
            self.assertIsNone(offer(z,t,p,"room")[0])

    def test_contact_exemption(self):
        snap,r=sample()
        v,_=offer(dict(r,focus=-5),5,snap,"room")
        price_each([v],[2.]*6,"reference")
        self.assertFalse(v["reference"]["defer"])

    def test_repeated_loss_only(self):
        snap,r=sample()
        rows=[offer(dict(r,taken=v),i,snap,"room")[0] for i,v in enumerate((0,10,10,13,13),5)]
        price_each(rows,[0]*10,"reference")
        self.assertFalse(any(q["reference"]["route"] for q in rows[:4]))
        self.assertTrue(rows[4]["reference"]["route"])

    def test_known_trajectory(self):
        a=dict(hp=np.array([10,10,20,20]),room=np.ones(4),map=np.ones(4),interacting=np.array([5,0,0,0]),pressed=np.zeros(4))
        states={0:dict(objectIds=[5]),1:dict(objectIds=[])}
        self.assertTrue(receipt(0,a,states,[0,1],5)["strong"])
        a["room"][2]=3
        self.assertFalse(receipt(0,a,states,[0,1],5)["restorative"])

    def test_rooms(self):
        a=np.array([1,1,1,1,1,0,1])
        self.assertEqual(list(grouped(a,[1,1,1,1,2,2,2],[1,1,2,2,2,2,2])),[(0,2),(2,4),(4,5),(6,7)])


if __name__=="__main__":
    unittest.main()
