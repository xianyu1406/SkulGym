import unittest
from interaction_receipts import assign,log_stages,sequence


def sample(t,focus=10,room=1):
    return dict(tick=str(t),mask="2048",room=str(room),focus=str(focus))

def event(t,i,slot,target=0,sec=""):
    return dict(tick=str(t),seq=str(i),at=str(4*i),unity=str(9+t),key="2048",room="1",focus="10",code=slot,target=str(target),seconds=str(sec))

def press(t,focus=10):
    return dict(t=t,focus=focus,room=1,received=True,pass_request=True,name="Key/X")

def evidence():
    controls=[sample(t)for t in range(5)]
    notes=[event(-1,0,"begin"),event(1,1,"press1",sec=9.03),event(1,2,"press-in",10),event(1,3,"press-out",10)]
    notes.extend(event(4,i+4,n)for i,n in enumerate(("export","quit","cleaned","shutdown")))
    return controls,notes


class TestReceipts(unittest.TestCase):
    def test_match(self):
        r,z=evidence()
        markers,clock,items=sequence(z,r,len(z))
        self.assertEqual(clock[0]["t"],1)
        a,b=assign(items,[press(0)],r)
        self.assertTrue(a[0]["confirmed"])
        self.assertEqual((a[0]["status"],a[0]["delay"],b),("called",1,[]))
        self.assertEqual(markers[-1][0],"shutdown")

    def test_ends(self):
        r,z=evidence()
        _,_,items=sequence(z,r,len(z))
        q,unused=assign(items,[press(0),press(1)],r)
        self.assertEqual([x["status"]for x in q],["not_observed","called"])
        q,unused=assign(items,[press(0)],r,limit=1)
        self.assertEqual(unused,[0])
        q,unused=assign(items,[press(0)],[r[0],dict(r[1],room="2"),*r[2:]])
        self.assertEqual(unused,[0])

    def test_wrong_receiver_and_missing_confirmation(self):
        r,z=evidence()
        for item in z[2:4]:item["target"]="17"
        items=sequence(z,r,len(z))[2]
        q,_=assign(items,[press(0)],r)
        self.assertEqual(q[0]["status"],"different")
        q,_=assign(items,[dict(press(0),received=False)],r)
        self.assertEqual(q[0]["status"],"missed_readback")

    def test_mismatch_rejected(self):
        for key,value in (("target","17"),("code","update-out"),("seq","4"),("key","0"),("tick","2"),("focus","7")):
            r,z=evidence()
            z[3][key]=value
            with self.assertRaises(ValueError):sequence(z,r,len(z))
        with self.assertRaises(ValueError):sequence(z[:3],r,3)

    def test_log(self):
        s,m=evidence()
        marks=sequence(m,s,len(m))[0]
        units=["[SkulGym study boundary] %s %d %d"%(k,t,f)for k,t,f in marks]
        a=log_stages(units,marks,[dict(method="sample",line=6)])
        self.assertEqual(a["anomalies"][0]["prior"],"shutdown")
        with self.assertRaises(ValueError):log_stages(units[:-1],marks,[])
