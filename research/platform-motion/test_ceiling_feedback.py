import unittest
from copy import deepcopy

from crossing_time import DECK
from test_crossing_time import fixture
from ceiling_feedback import (aftermath, f, inputs, layout, measures, predict, received_gap,
                              tolerance_step, train)


def model():
    return dict(base=f(.017),central=f(.030),upper=f(.04))


def state(**other):
    base=dict(x=1.,y=.75,width=.5,height=1.,head="one",version=1,room=1,ready=True,
              sampled=262143,lock=False,evade=False,masked=2,held=2,ceiling=False,activity="")
    return dict(base,**other)


class Tests(unittest.TestCase):
    def test_unchanged_after_translation(self):
        a=dict(lines=[(1.,3.,2.,1.),(.5,2.,3.,3.)],ground={0:DECK.pack(1.,3.,2.,0)})
        b=dict(lines=[(3.5,5.,5.,3.),(3.,5.,5.,1.)],ground={7:DECK.pack(3.,5.,5.,0)})
        self.assertEqual(layout(a),layout(b))
        b["ground"][7]=DECK.pack(3.,5.,5.,1)
        self.assertNotEqual(layout(a),layout(b))

    def test_fewer_and_different_examples(self):
        a=dict(source="development",measured=(.021,.025),sample="a")
        samples=[a]*10
        with self.assertRaises(ValueError):
            train(samples)
        samples.append(dict(a,sample="b",measured=(.1,.1)))
        c=train(samples)
        self.assertEqual(c["central"],f(.021))
        self.assertEqual(c["upper"],f(.1))
        with self.assertRaises(ValueError):
            train([*samples,dict(a,source="later")])
        samples.append(dict(a,measured=None))
        self.assertEqual(train(samples)["miss"],1)

    def test_edge_distance(self):
        a=state()
        b=state(y=.94,ceiling=True)
        prediction=dict(free_y=.95)
        err=received_gap(a,b,prediction,[(0.,2.,2.5),(1.7,3.,1.97),(.9,1.2,1.97)])
        self.assertAlmostEqual(err[0],.03)
        self.assertAlmostEqual(err[1],.02)
        self.assertIsNone(received_gap(a,b,prediction,[(0.,2.,2.5)]))
        self.assertIsNone(received_gap(a,state(),prediction,[(0.,2.,1.78)]))

    def test_original_unchanged(self):
        radii=model()
        cap=[(0.,2.,2.)]
        self.assertEqual(predict(state(),1.,1.,.15,cap,radii),255)
        self.assertEqual(predict(state(),1.,.975,.225,cap,radii),252)
        self.assertEqual(predict(state(),1.,.965,.215,cap,radii),176)
        self.assertEqual(predict(state(),1.,.9,.15,cap,radii),0)
        self.assertEqual(predict(state(),1.,1.,0.,cap,radii),0)
        self.assertEqual(predict(state(),3.,.975,.225,cap,radii),232)
        self.assertEqual(predict(state(x=2.499),2.499,.99,.24,cap,radii),192)

    def test_one_sided_tolerance(self):
        h,q,g=fixture()
        self.assertEqual(tolerance_step(q[10],q[11],g[4,2]),("ok",False))
        q[11]["width"]+=1/2048
        self.assertEqual(tolerance_step(q[10],q[11],g[4,2]),("ok",True))
        a,_,_=inputs(h,q,g)
        q[11].update(x=-123.,y=-112.,ceiling=False)
        self.assertEqual(a,inputs(h,q,g)[0])
        q[11]["height"]+=1/512
        self.assertEqual(tolerance_step(q[10],q[11],g[4,2])[0],"boundary")
        q[11].update(height=.9,head="other")
        self.assertEqual(tolerance_step(q[10],q[11],g[4,2])[0],"boundary")

    def test_sustained_uncertain(self):
        rows={5:state(),6:state(),7:state()}
        self.assertEqual(aftermath(4,rows),"no_rise")
        rows[6]=state(y=.9)
        self.assertEqual(aftermath(4,rows),"continued")
        for k,v in (("masked",16),("activity","special"),("held",1),("version",2),("head","changed")):
            copy=deepcopy(rows)
            copy[6][k]=v
            self.assertEqual(aftermath(4,copy),"unknown")

    def test_false_positive_is_not_a_gain(self):
        r=dict(sample="a",head="m",shape="n",label=True,prediction=8,after="continued")
        v=measures([r,dict(r,label=False)])
        z=v["variants"]["median_extent"]
        self.assertEqual(z["added"],1)
        self.assertEqual(z["fp_added"],1)
        self.assertEqual(z["after"],{"continued":1})
        self.assertEqual(measures([])["variants"]["base"]["tp"],0)


if __name__=="__main__":
    unittest.main()
