import unittest
import numpy as np
from early_contact import label,features,metrics,train,predict,budget,MODELS


def example():
    ego=dict(x=1.,y=0.,height=1.,width=.2,facing=1,vy=0.,floor=0,airLeft=1,canDash=True)
    other=dict(x=4.,y=.2,vx=-.18,vy=0.,id=9,slot=2,deck=0,half=.3,height=1.,hidden=0)
    return dict(t=0,form="a",body=ego,prior=2,dynamics=dict(air=.09,walk=.08),life=dict(canJump=1,shield=0,hp=40),
                risks=[],units=[other],result=dict(valid=1),geometry=dict(room=1))


class Ranking(unittest.TestCase):
    def test_ties(self):
        y=np.array([1.,0.,1.,0.]);p=np.full(4,.5)
        r=metrics(p,y,budget(p))
        self.assertEqual(r["ap"],.5)
        self.assertAlmostEqual(r["fixed"]["coverage"],.05)
        s=np.array([.7,.7,.6,.6]);t=metrics(s,y,budget(s))
        self.assertEqual(t["ap"],.5)
        self.assertAlmostEqual(t["fixed"]["precision"],.5)
    def test_ranking(self):
        p=np.arange(40.)/50;y=(p>.59).astype(float)
        r=metrics(p,y,budget(p))
        self.assertEqual(r["ap"],1);self.assertEqual(r["fixed"]["mass"],2.)
        self.assertEqual(r["hits"],10)
        self.assertLess(metrics(p[::-1],y,budget(p))["ap"],.5)
    def test_masked(self):
        p=np.full(5,.2);r=metrics(p,np.zeros(5),budget(p));self.assertIsNone(r["ap"])
        self.assertEqual(metrics(np.array([]),np.array([]),budget(p)),dict(n=0))
    def test_delay(self):
        q=[dict(room=1,taken=0,mask=0,held=0,sampled=262143,hp=80)for k in range(10)]
        for k in [2,3,8,9]:
            t=[dict(a,taken=int(i>=k))for i,a in enumerate(q)]
            self.assertEqual(label(t,None,0)[0][0],int(3<=k<=8))
        q[2]["held"]=1;self.assertIsNone(label(q,None,0)[0])
    def test_target_and_form_ids_not_features(self):
        x=example();first=features(x)
        x["t"]=102;x["form"]="b";x["units"][0].update(id=-41,slot=7);x["geometry"]["room"]=22
        self.assertEqual(first,features(x))
        x["units"][0]["vx"]=.18
        self.assertTrue(any(z!=first[k]for k,z in features(x).items()))
        self.assertTrue(all(z==first[k]for k,z in features(x).items() if not k.startswith("velocity.")))
    def test_training_only(self):
        x=np.arange(200.).reshape(50,4);x[:,3]=1;y=(x[:,0]>140).astype(float)
        names=["shapes.a","self.x","body.x","velocity.dx"]
        for method in MODELS:
            p=train(x,y,names,method);original=predict(x,p)
            x2=np.vstack((x,[1000.,-99.,7.,3.]))
            np.testing.assert_allclose(predict(x2,p)[:-1],original)
            self.assertNotIn(3,p["columns"])
        self.assertGreater(original[-1],original[0])
if __name__=="__main__":unittest.main()
