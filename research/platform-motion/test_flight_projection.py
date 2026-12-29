import io
import unittest
from test_jump_witness import flat
from jump_witness import classify
from flight_projection import (aggregate,encode,measured,number,INPUT,LIMIT,VARIANTS,
                               pack_scene)


def path(floor=7,first=3):
    return [dict(x=1.,y=0.,surface=floor if k+1>=first else -1,wall=False,roof=False,
                 hazard=False,launch=k==0,drop=False)for k in range(LIMIT)]


def sample(plan):
    rows=flat()
    for r in rows:r.update(width=.3,height=1.)
    case=classify(rows,0)
    trials=measured({0:{k:plan for k in VARIANTS}},rows,[case])
    return aggregate(trials)["primary"]["motion"]["feedback"]


class TestFlight(unittest.TestCase):
    def test_landed(self):
        v=sample(path())
        self.assertEqual((v["n"],v["known"],v["exact"],v["close"],v["steady"]),(1,1,1,1,1))
        self.assertEqual(v["time_error"]["mean"],0)
        self.assertEqual(v["curve"]["6"]["dx"]["n"],0)

    def test_wrong_support(self):
        v=sample(path(2))
        self.assertEqual((v["n"],v["known"],v["exact"],v["close"]),(1,1,0,0))
        v=sample(path(first=10))
        self.assertEqual((v["known"],v["exact"],v["close"]),(1,1,0))

    def test_censor(self):
        v=sample(path(first=90))
        self.assertEqual((v["n"],v["known"],v["missing"],v["close"]),(1,1,1,0))
        self.assertEqual(v["time_error"]["n"],0)

    def test_controls_no_leak(self):
        a=flat()[0]
        a.update(floor=0,left=0.,right=3.,top=1.,t=3,dx=.01,vy=.2,facing=1,evade=False,
                 width=.2,height=1.2,body_live=True,dash_ready=True,deck=2)
        terrain=dict(idx=0,t=2,floors=[(0,3,1,4)],segment=[],spike=[])
        out=io.BytesIO()
        pack_scene(out,[(1,2)],{(1,2):terrain})
        self.assertEqual(len(out.getvalue()),40)
        self.assertEqual(len(encode(a,terrain,{"demo":1})),INPUT.size)
        with self.assertRaises(ValueError):
            encode(a,dict(terrain,t=4),{"demo":1})
        with self.assertRaises(ValueError):
            encode(a,dict(terrain,floors=[(0,3,1,2)]),{"demo":1})
        with self.assertRaises(ValueError):
            number("nan")


if __name__=="__main__":
    unittest.main()
