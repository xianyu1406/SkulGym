import io
import struct
import unittest
from copy import deepcopy

from signal_response import ground_effect, joint_effect, relate, stats, timing, verify_ground, verify_joint


def movement(key):
    return dict(valid=1,complete=1,key=key,limit=False,target=4,source=2,duration=12,action=1,
           depth=2,aim=2.,cost=5.,delay=0,departure=1.,second=8,boost=-1,work=120)


def choice(key):
    q=dict(id=8,mask=key,first=11,floor=4,clipped=0,risk=0,loss=0,path=2)
    return dict(selected=q, inc=dict(q), attack=dict(q),safe=dict(q),joint=dict(q),
             chosen=8,preferred=8,stable=True)


def costs():
    return [dict(touch=n,clamped=0,microseconds=2.)for n in (0,1,2,3)]


class TestComparison(unittest.TestCase):
    def test_ground_unavailable(self):
        a,b=movement(18),dict(movement(-1),valid=0,complete=0)
        result=ground_effect(a,b,18)
        self.assertTrue(result["valid"] and result["complete"])
        self.assertFalse(result["key"] or result["support"] or result["ready"])
        self.assertFalse(ground_effect(a,dict(b,valid=1,key=-2),18)["ready"])

    def test_signal_alone_differs(self):
        v=[movement(k)for k in (2,18,2,2)]
        r=relate("ground",12,3,v,costs(),2)
        self.assertTrue(r["canceled"])
        self.assertFalse(r["only_both"])
        report=stats([r])
        self.assertEqual(report["pairs"]["signal"]["aligned_changes"],1)
        self.assertEqual(report["pairs"]["add_stop"]["alternate_matches"],1)
        self.assertEqual(report["pairs"]["signal"]["jump"],1)

    def test_interaction(self):
        v=[choice(k)for k in (17,17,17,18)]
        r=relate("joint",4,0,v,costs(),17|128)
        self.assertTrue(r["only_both"])
        self.assertEqual(r["observed"],17)
        self.assertEqual(stats([r])["only_both"],1)
        self.assertFalse(r["pairs"]["both"]["actor"])
        self.assertTrue(r["pairs"]["both"]["steer"])

    def test_score_change_is_not_always_a_key(self):
        a=choice(17)
        b=deepcopy(a)
        b["selected"]["clipped"]=4
        result=joint_effect(a,b,17)
        self.assertTrue(result["any"] and result["chosen"] and result["contact"])
        self.assertFalse(result["key"])
        self.assertEqual(stats([])["n"],0)

    def test_no_change_without_exposure(self):
        sample=[choice(k)for k in (17,17,17,18)]
        metric=costs();metric[-1]["touch"]=0
        with self.assertRaises(ValueError):
            relate("joint",1,0,sample,metric,17)
        for i in (0,1):
            with self.assertRaises(ValueError):
                timing(io.BytesIO(struct.pack("<iiq",1,1,10)),i,100)
        self.assertEqual(timing(io.BytesIO(struct.pack("<iiq",1,0,25)),1,1000)["microseconds"],25000.)

    def test_inputs_bound(self):
        a=choice(17)
        for name in ("inc","joint","attack","safe"):
            a[name].update(cost=2.,x=4.,y=3.,window=3)
        record=dict(result=dict(selected=0,nominal=0,stable=True),units=[dict(id=8)],options=deepcopy(a))
        verify_joint(record,a)
        record["options"]["safe"]["loss"]=1
        with self.assertRaises(ValueError):
            verify_joint(record,a)
        data=dict(acts=[movement(18)],order=1,t=123)
        seen=dict(tick=123,id=1,valid=1,complete=1,depth=2,op=1,target=4)
        verify_ground(data,seen)
        with self.assertRaises(ValueError):
            verify_ground(data,dict(seen,id=2))


if __name__=="__main__":
    unittest.main()
