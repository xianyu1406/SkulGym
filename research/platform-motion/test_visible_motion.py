import unittest
from visible_motion import segments,velocity_metrics,at_point,overlaps
from threat_outcomes import chronological,defense,early,predictions,motion_compare,event_counts,receiver
from threat_stream import BITS

def mark(t,x=0.,v=.2):
    flags=sum(1<<BITS.index(k)for k in ("valid","collected","ready","projectile_channel"))
    return dict(t=t,room=1,x=0.,y=0.,x0=0.,y0=0.,width=.25,height=1.,flags=flags,
        key=0,held=0,shot=[(17,x,.5,v,0.,0.,5.,.2,.2)],enemy=[(-5,)],box=[],risk=[],source=0,
        taken=0,shield=0,sequence=1,p3=.25,p9=.4,p21=.7,dt=1/60,unity_dt=1/60,moving=0,protection=0,cost=0.,threshold=0.)


def state(n=31):
    return [mark(i,i*.2)for i in range(n)]


class Motion(unittest.TestCase):
    def test_units(self):
        z=velocity_metrics(list(segments(state())))
        self.assertEqual(z["active"]["pairs"],30)
        self.assertLess(z["active"]["raw"]["per_sample"]["mean"],1e-8)
        self.assertAlmostEqual(z["active"]["hz60"]["per_sample"]["mean"],.2*(1-1/60))
        self.assertAlmostEqual(z["active"]["directional"]["median"],1)
    def test_allow_for_seconds(self):
        q=[mark(j,j*.1,6.)for j in range(8)]
        z=velocity_metrics(list(segments(q)))
        self.assertLess(z["active"]["game"]["per_sample"]["mean"],1e-8)
        self.assertAlmostEqual(z["active"]["raw"]["per_sample"]["mean"],5.9)
    def test_gaps(self):
        s=state(9);s[4]["shot"]=[];s[8]["room"]=4
        q=velocity_metrics(list(segments(s)))
        self.assertEqual(q["returning"],1)
        self.assertEqual(q["all"]["pairs"],5)
        self.assertEqual(q["repeatable"]["pairs"],3)
    def test_inactive(self):
        v=[mark(j,0.,0.)for j in range(5)]
        s=velocity_metrics(list(segments(v)))
        self.assertEqual(s["active"]["pairs"],0)
        self.assertEqual(s["no_speed"]["pairs"],4)
        self.assertEqual(s["all"]["directional"]["n"],0)
    def test_swept_box(self):
        q=mark(0);q["box"]=[(2,0,1.9,0.,2.1,1.,-.5,0.,0)]
        self.assertFalse(overlaps(q,q,1)["box"])
        z=overlaps(q,q,4)
        self.assertTrue(z["box"]and z["motion"]and z["union"])
        self.assertFalse(z["active"]or z["shared"])
        q["box"]=[(2,0,1.9,0.,2.1,1.,-.5,0.,1.)]
        self.assertTrue(overlaps(q,q,4)["active"])
    def test_oriented(self):
        x=(3.,1.,0.,0.,5.,5.,3.,.7071,.7071,4.,.15,5,14)
        self.assertFalse(at_point(x,5,mark(0)))
        q=mark(0);q.update(x0=3.,y0=.5)
        self.assertTrue(at_point(x,5,q))
        self.assertFalse(at_point(x,4,q))


class Late(unittest.TestCase):
    def test_time(self):
        q=state()
        for n in range(7,10):q[n]["flags"]|=1<<BITS.index("evading")
        q[5]["key"]=32;q[6]["held"]=32
        x=defense(q,dict(t=11,room=1))
        self.assertEqual(x["classification"],"ended_within_six")
        self.assertEqual((x["press"],x["entered"],x["read"]),([6],[4],[6]))
        self.assertEqual(defense(q,dict(t=10,room=1))["classification"],"active_prior")
        self.assertEqual(defense(q,dict(t=21,room=1))["classification"],"other")
    def test_prediction(self):
        q=state()
        for x in q[8:]:x["taken"]=5.
        p=predictions(q,3,"p3")
        self.assertEqual((p["predictions"],p["censored"],p["all"]["positive"]),(31,3,3))
        q[6]["room"]=0
        self.assertEqual(len(list(chronological(q,dict(t=9,room=1),9))),2)
    def test_indirect(self):
        q=state()
        q[7]["source"]=-5;q[7]["box"]=[(2,0,-.5,0.,.5,.5,0.,0.,1)]
        original=dict(t=10,room=1)
        result=early(q,original,dict(owner=-5,shot=17),6)
        self.assertEqual(result["max_lead"]["relevant"],3)
        self.assertEqual(result["max_lead"]["shared"],0)
        self.assertEqual(result["latest"]["projectile"],1)
        other=early(q,original,dict(owner=-6,shot=7),6)
        self.assertEqual(other["max_lead"]["relevant"],0)
        self.assertIsNone(other["latest"]["projectile"])
        self.assertEqual(motion_compare(q)["summary"]["all"]["n"],5)
    def test_ambiguity(self):
        q=state()
        hit=dict(interior=False,amount=2.)
        self.assertEqual(receiver(dict(t=1,change=2.),q,{1:[hit,hit]})[1],"multiple")
        self.assertEqual(receiver(dict(t=1,change=5.),q,{1:[hit]})[1],"amount")
        self.assertEqual(receiver(dict(t=1,change=2.),q,{1:[hit]})[1],"linked")
        self.assertEqual(event_counts([])["groups"]["all"]["n"],0)
if __name__=="__main__":unittest.main()
