import unittest
from dash_phase import phase, clean, predict, estimate
from dash_path import path, admit, score

def sample(n, airborne=True, duration=8,hold=5):
    z={}
    for i in range(n):
        q=dict(tick=str(i),mask="34" if not i else "2",held="34"if i==1 else "2",sampled="262143",
               actorReady="1",inputLock="0",head="x",ground="0"if airborne else"1",version="1",room="1",
               dash="1"if not i else"0",left="0",right="0",ceiling="0",damageTaken="0",facing="1",
               x=str(.3*max(0,i-1)),y=str(5 if i<=hold else 5-.03*(i-hold)),vy="0"if i<=hold else "-1",
               action="Dash"if 0<i<=duration else "",evade="1"if 0<i<=4 else "0")
        z[i]=q
    return z,[int(r["mask"])for r in z.values()]


class TestDash(unittest.TestCase):
    def test_separate_boundaries(self):
        a,b=sample(17)
        x=phase(0,a,b)
        self.assertEqual([x[k]for k in ("suspended","evasion","action","through")],[5,4,8,9])
        self.assertTrue(clean(x,True))
        self.assertTrue(admit(x))

    def test_missing_or_interrupted(self):
        a,b=sample(17)
        for key,v,state in (("room","2","scene"),("head","y","switch"),("held","8192","unverified")):
            c=phase(0,{**a,4:{**a[4],key:v}},b)
            self.assertEqual(c["status"],state)
            self.assertFalse(clean(c))
        del a[6]
        self.assertEqual(phase(0,a,b)["status"],"gap")
        del a[0]
        self.assertEqual(phase(0,a,b)["status"],"no_state")

    def test_event_ends_and_collision(self):
        a,b=sample(17)
        for key,v in (("left","1"),("right","1"),("ceiling","1"),("damageTaken","1")):
            c=phase(0,{**a,4:{**a[4],key:v}},b)
            self.assertFalse(clean(c))
        b[3]=32;a[4]["held"]="32"
        self.assertEqual(phase(0,a,b)["status"],"repeat")

    def test_context_and_time(self):
        a,b=sample(17)
        z=phase(0,a,b)
        r=[dict(z,t=k)for k in [0,9,18,28,60]]
        self.assertEqual([x["n"]for x in predict(r)],[0,0,1,3,4])
        self.assertEqual([x["available"]for x in score(r)],[False,False,False,True,True])
        self.assertEqual(score(r)[3]["motion"],5)
        self.assertEqual(estimate([]),14)
        self.assertRaises(ValueError,score,[r[0],r[0]])

    def test_no_ground_only_or_future_actor(self):
        z=phase(0,*sample(17,False))
        a=phase(0,*sample(17))
        self.assertFalse(clean(z,True))
        self.assertIsNone(path([z,z]))
        self.assertIsNone(path([a]))
        self.assertEqual(path([a,z])["hold"],5)
        self.assertIsNone(path([a,dict(a,action=12)]))
        q=score([a,dict(a,t=20),dict(a,t=40,form="y")])
        self.assertFalse(q[-1]["available"])
