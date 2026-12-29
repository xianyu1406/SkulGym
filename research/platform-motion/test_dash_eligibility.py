import unittest
from dash_eligibility import anchor,availability,opportunity,report


class Eligibility(unittest.TestCase):
    def test_alignment(self):
        self.assertIsNone(anchor(2))
        self.assertEqual([anchor(i)for i in range(3,9)],[0]*6)
        self.assertEqual(anchor(9),6)
    def test_unobserved(self):
        state=[dict(room=1,mask=0,valid=1,held=0)for _ in range(9)]
        v=dict(evade="0",sampled=262143,dash="0",inputLock="0")
        obs={k:v for k in range(1,6)};item=dict(t=8,room=1)
        self.assertEqual(availability(item,state,obs)["status"],"unknown")
        obs[0]=v;self.assertEqual(availability(item,state,obs)["status"],"unavailable")
        obs[0]=dict(v,dash="1");self.assertEqual(availability(item,state,obs)["status"],"possible")
        state[0]["held"]=32;self.assertEqual(availability(item,state,obs)["status"],"unavailable")
    def test_gates(self):
        q=[dict(room=1,mask=0,held=0,sampled=262143,taken=int(i>=3),hp=100)for i in range(10)]
        forecast=dict(valid=True,ready=False,prior=0)
        def test():return opportunity(5,1,q,None,[],{}, {0:forecast})[1]
        self.assertEqual(test(),"not_ready")
        forecast.update(prior=32);self.assertEqual(test(),"previous_dash_key")
        forecast.update(ready=True,prior=0);self.assertEqual(test(),"available")
        self.assertEqual(opportunity(5,1,q,None,[dict(reason="empty")],{},{}),(0,"empty"))
    def test_multiple(self):
        x=dict(t0=12,tag="a",gate="available",change=1,sparse=dict(status="possible",prior_press=[]))
        self.assertEqual(report([x,x])["accepted_windows"],1)
        self.assertEqual(report([x,dict(x,tag="b")])["accepted_windows"],2)
if __name__=="__main__":unittest.main()
