import unittest

from test_single_feedback import pose
from unexplained_motion import consecutive,projection,decay,solve,metrics


def sample(v=(.1,.2,.5),vx=6.,dt=1,physical=False):
    data=[pose(i,x=p,y=0.,dx=vx,vy=0.)for i,p in enumerate(v)]
    if physical:data[-1]["wall"]=True
    clocks=[{"has_animation":dt is not None,"animation":0 if dt is None else dt/60}for _ in data]
    return solve(data,clocks,dict(x=v[-1]+.1,y=-.01,floor=-1,flags=0),dict(g=.01))


class ResidualTest(unittest.TestCase):
    def test_rate_along_velocity(self):
        a=pose(0,x=0.,y=0.)
        self.assertAlmostEqual(projection(a,pose(1,x=.04,y=25,dx=6,vy=0)),.4)
        self.assertEqual(projection(a,pose(1,x=1,y=0.,dx=6,vy=0)),1)
        self.assertEqual(projection(a,pose(1,x=-1,y=0.,dx=6,vy=0)),0)
        self.assertIsNone(projection(a,pose(1,dx=0,vy=0)))

    def test_inertia_can_decay(self):
        self.assertAlmostEqual(decay(-.25,-.35),-.15)
        self.assertEqual(decay(.2,.6),0)
        self.assertEqual(decay(-.1,.2),-.1)
        self.assertEqual(decay(.1,None),.1)
        self.assertEqual(decay(.1,.08),.1)

    def test_external_motion_separate(self):
        r=sample((0.,-.45,-.85),vx=0)
        self.assertAlmostEqual(r["term"],-.4)
        self.assertAlmostEqual(r["points"]["waning"][0],-1.10)
        self.assertTrue(r["slowing"])

    def test_partial_step_when_time_missing(self):
        r=sample((0.,.034,.068),dt=None)
        self.assertAlmostEqual(r["guess"],.34)
        self.assertAlmostEqual(r["points"]["project"][0],.102)
        self.assertAlmostEqual(r["points"]["project"][1],-.01*.34**2)

    def test_collisions_suppress_direct_offset(self):
        r=sample(physical=True)
        self.assertIsNone(r["term"])
        self.assertEqual(r["points"]["waning"],r["points"]["original"])
        self.assertFalse(consecutive(None,pose(1)))

    def test_paired_losses(self):
        rows=[]
        for i in [0,1]:
            e={k:.2 if i==1 else .05 for k in sample()["points"]}
            e["original"]=.16 if i==0 else .1
            rows.append(dict(tag="s",window=0,error=e))
        c=metrics(rows)["methods"]["waning"]
        self.assertEqual((c["extra"],c["rescued"],c["better"],c["worse"]),(1,1,1,1))


if __name__=="__main__":
    unittest.main()
