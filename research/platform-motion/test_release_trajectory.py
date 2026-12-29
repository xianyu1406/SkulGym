import unittest
from io import BytesIO
from release_trajectory import MOVE, PLAN, lawful, proposal, travel


def sample():
    c = dict(request=[50,58,2,4,6,2,8,0,0], ceiling=0, before=0, current=0)
    p = dict(valid=True, complete=True, kind=2, target=4, op=2, mask=24,
             travel=dict(roof=0,wall=0,risk=0,support=4))
    return c,p


class SameSupport(unittest.TestCase):
    def test_uncertain_is_not_assumed(self):
        c,p = sample()
        self.assertTrue(lawful(c,p))
        for field, value in (("complete", False), ("kind",1), ("mask",16), ("target",9)):
            self.assertFalse(lawful(c,dict(p,**{field:value})))
        for field,value in (("current",32), ("before",16), ("ceiling",1)):
            self.assertFalse(lawful(dict(c,**{field:value}),p))
        self.assertFalse(lawful(c,None))

    def test_collision_reports(self):
        c,p=sample()
        for key in ("roof","wall","risk","support"):
            self.assertFalse(lawful(c,dict(p,travel=dict(p["travel"],**{key:1}))))

    def test_no_landing(self):
        raw=MOVE.pack(0,-1,-1,-1,0,0,0,12.,4.)
        x=travel(BytesIO(raw))
        self.assertEqual(x["step"],-1)
        with self.assertRaises(ValueError):
            travel(BytesIO(MOVE.pack(0,-1,3,2,0,0,0,1.,2.)))

    def test_paired_mask(self):
        p=PLAN.pack(1,1,0,0,2,24,4,2,1,9,57,0.,1.,2.)
        m=MOVE.pack(24,1,9,4,0,0,0,1.,2.)
        self.assertEqual(proposal(BytesIO(p+m))["mask"],24)
        with self.assertRaises(ValueError):
            proposal(BytesIO(p+MOVE.pack(16,1,9,4,0,0,0,1.,2.)))


if __name__ == "__main__":
    unittest.main()
