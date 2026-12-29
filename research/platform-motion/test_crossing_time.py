import unittest
from crossing_time import (ANSWER,compare,eligibility,layers,prepare,read_result,report,temporal)


def fixture():
    scene=dict(start=0, origin={"graph.tsv","geometry.tsv"}, lines=[(0,2,3,-1)], ground={2:0},
               layout="sample",bytes=b"fixture")
    row=dict(t=10,room=4,version=2,x=.1,y=2.,width=.3,height=.9,vy=15.,dt=1/60,facing=1,
        ground=True,air=0,floor=2,evade=False,dash=True,ready=True,lock=False,masked=18,
        ceiling=False,held=2,sampled=262143,head="a",activity="",guided=True)
    nxt=dict(row,t=11,y=2.2,held=18,ground=False,ceiling=True)
    spans=[dict(group="different",stop="land",t=10,through=1)]
    return spans,{10:row,11:nxt},{(4,2):scene}


class Sweep(unittest.TestCase):
    def test_no_future_in_binary(self):
        spans,q,g=fixture()
        a,lookup,_,_=prepare(spans,q,g)
        q[11].update(x=100.,y=200.,vy=-12.,ceiling=False,activity="skill",masked=0)
        b,later,_,_=prepare(spans,q,g)
        self.assertEqual(a,b)
        self.assertNotEqual(later[10]["label"],lookup[10]["label"])

    def test_geometry_and_control(self):
        h,q,g=fixture()
        a,b=q[10],q[11]
        s=g[(4,2)]
        for patch,reason in ((dict(held=0),"control"),(dict(head="new"),"boundary"),
                             (dict(width=.4),"boundary"),(dict(lock=True),"body")):
            self.assertEqual(eligibility(a,dict(b,**patch),s),reason)
        self.assertEqual(eligibility(a,b,None),"geometry_missing")
        self.assertEqual(eligibility(a,b,dict(s,start=11)),"late_geometry")
        self.assertEqual(eligibility(dict(a,ceiling=True),b,s),"existing_contact")
        self.assertEqual(eligibility(dict(a,floor=9),b,s),"ground_missing")
        self.assertEqual(eligibility(a,b,s),"ok")

    def test_scope(self):
        _,q,_=fixture()
        a=q[10]
        self.assertTrue(layers(a)["primary"])
        self.assertFalse(layers(dict(a,masked=32))["motion"])
        self.assertFalse(layers(dict(a,evade=True))["motion"])
        self.assertFalse(layers(dict(a,dt=0))["normal"])
        self.assertFalse(layers(dict(a,activity="skill"))["simple"])

    def test_rare_events(self):
        base=dict(sample="a",head="u",layout="shape",episode=True,primary=True,simple=True,
                  guided=True,normal=True,motion=True,clean=True,approved=True,origin=10)
        observations=[dict(base,point=i,label=e,prediction=bits)for i,e,bits in (
            (14,False,1),(15,True,4),(16,False,4),(17,True,17))]
        r=report(observations)
        s=r["primary"]
        self.assertEqual(s["models"]["end"]["near"],2)
        self.assertEqual(s["models"]["extent"]["tp"],1)
        self.assertEqual(s["models"]["extent"]["better"],2)
        self.assertEqual(s["models"]["extent"]["worse"],2)
        self.assertEqual(s["models"]["entry"]["flight_tp"],0)
        self.assertIsNone(s["models"]["entry"]["precision"])
        self.assertIsNone(compare([])["models"]["end"]["recall"])

    def test_no_reused_contacts(self):
        self.assertEqual(temporal([3,4,5],[4]),1)
        self.assertEqual(temporal([7],[6,8]),1)
        self.assertEqual(temporal([7,8],[6,8,9]),2)
        self.assertEqual(temporal([7,11],[9]),0)

    def test_tokens(self):
        h,q,g=fixture()
        _,ref,_,_=prepare(h,q,g)
        packet=ANSWER.pack(10,17,1,.1,2.3,.2,2.1,True,True,False)
        self.assertEqual(read_result(packet,ref)[0]["prediction"],17)
        with self.assertRaises(ValueError):
            read_result(ANSWER.pack(10,2,1,.1,2.3,.2,2.1,True,True,False),ref)
        with self.assertRaises(ValueError):
            read_result(packet+packet,ref)
        with self.assertRaises(ValueError):
            prepare(h*2,q,g)


if __name__=="__main__":
    unittest.main()
