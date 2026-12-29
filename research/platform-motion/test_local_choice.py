import base64
import unittest
from local_choice import allocation,trace_row,provenance,follow,stats,FULL,MISSING,STAGES


def arm_sample():
    plan=base64.b64encode(bytes([5])+bytes(31)).decode("ascii")
    tests=[(1,False),(6,True),(12,True),(126,True),(246,True),(23880,True)]
    truth=[(-1,-1,0),(0,1,126),(-1,-1,126),(1,0,246),(2,1,366),(-1,-1,366)]
    cells=[dict(tick=t,different=int(v),eligible=int(k!=-1),index=k,arm=a,next=b)
           for (t,v),(k,a,b)in zip(tests,truth)]
    return plan,tests,cells


def make_signal():
    q=dict(t=0,foes=[6,7],base=6,proposal=7,assignment=1)
    state=dict(room=1,actor=7,mask=0,held=0,sampled=FULL,taken=4,hp=16,fought=1)
    s=[dict(state)for i in range(121)]
    return q,s,{},dict(state),"paused"


class Assignment(unittest.TestCase):
    def test_assignment(self):
        q=arm_sample();sel=list(allocation(*q))
        self.assertEqual([(t,a)for t,a,_ in sel if a!=-1],[(6,1),(126,0),(246,1)])
        q[-1][3]["arm"]=1
        with self.assertRaises(ValueError):list(allocation(*q))
    def test_discontinuity(self):
        p,t,c=arm_sample()
        with self.assertRaises(ValueError):list(allocation(p,t,c[1:]))
        with self.assertRaises(ValueError):list(allocation(p,t[1:],c))
    def test_boundaries(self):
        q=make_signal();q[2][21]=[(6,4.)];q[2][22]=[(7,3)]
        r=follow(*q)
        self.assertEqual((r["primary"],r["target_first"],r["credited"]),(1,23,7.))
        del q[2][21];self.assertEqual(follow(*q)["primary"],0)
        q[2][2]=[(1212,12.)];self.assertEqual(follow(*q)["primary"],0)
    def test_transition(self):
        q=make_signal();q[1][10]["room"]=2
        q[2][10]=[(7,3)]
        r=follow(*q)
        self.assertEqual((r["exit_at"],r["primary"],r["credited"]),(10,0,3))
        q[2][9]=[(7,1)];self.assertEqual(follow(*q)["primary"],1)
    def test_unknown_safe(self):
        q=make_signal();q[1][10]["held"]=1;r=follow(*q)
        self.assertFalse(r["closed"]);self.assertIsNone(r["primary"])
        q[2][1]=[(6,2.)]
        self.assertEqual(follow(*q)["primary"],1)
    def test_death(self):
        q,s,w,final,status=make_signal()
        final=dict(final,hp=0,taken=20)
        r=follow(q,s[:6],w,final,"death")
        self.assertEqual((r["primary"],r["dead"],r["closed"],r["hurt"]),(0,True,True,16))
    def test_stages(self):
        raw=dict.fromkeys(STAGES,1)
        raw.update(tick=1,navCount=1,nav=2,room=1,fights=1,fight=1,instant=MISSING,issued=1)
        base=dict(tick=1,room=1,mask=1,fought=1)
        r=trace_row(1,base,raw,1)
        self.assertEqual(provenance(r,2)["stage"],"different_at_source")
        self.assertEqual(provenance(r,1)["stage"],"preserved")
        r["fight"]=2;self.assertEqual(provenance(r,2)["stage"],"overridden")
        self.assertEqual(provenance(r,1)["stage"],"converged")
        raw["retime"]=MISSING
        with self.assertRaises(ValueError):trace_row(1,base,raw,1)
    def test_centering(self):
        def row(a,success):
            q=make_signal()
            if success:q[2][1]=[(6,1.)]
            return dict(assignment=a,outcome=follow(*q),readback=True,realized=True,entry_mask=1,layer=dict(stage="preserved"))
        a=row(1,True);b=row(0,False)
        self.assertEqual(stats([a,b])["effect_bounds"],[1.,1.])
        a["outcome"]["primary"]=None
        self.assertEqual(stats([a,b])["effect_bounds"],[0.,1.])
        self.assertIsNone(stats([a,b])["raw_difference"])
        self.assertIsNone(stats([])["effect_bounds"])
if __name__=="__main__":unittest.main()
