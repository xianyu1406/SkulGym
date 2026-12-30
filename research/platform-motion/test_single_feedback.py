import unittest

from single_feedback import estimate,errors,gap,score,association
from jump_witness import COUNTERS


def pose(t,**extra):
    p=dict(room=1,version=3,t=t,key=2,held=2,sampled=262143,meta=513,body_live=True,player=4,
           form="test",epoch=1,x=.12*t,y=.2*t,vy=9.,evade=False,roof=False,wall=False)
    return dict(p,**dict.fromkeys(COUNTERS,0))|extra


def trial(previous,now,f,contacts=0):
    unit=dict(animation=1/60,has_animation=True)
    clock=dict(has_animation=f is not None,animation=(f or 0)/60)
    standard=dict(x=now["x"]+.1,y=now["y"]+.13,floor=-1,flags=contacts)
    return estimate(previous,now,unit,clock,standard,dict(air=.1,g=.02))


class MeasuredFeedback(unittest.TestCase):
    def test_unit_clock(self):
        q=trial(pose(0),pose(1),1.)
        self.assertEqual(q["points"]["engine"],q["points"]["clock"])
        self.assertEqual(q["points"]["feedback"],(.24,.33))

    def test_exact_pause_and_partial(self):
        q=trial(pose(0),pose(1),0.)
        self.assertEqual(q["points"]["feedback"],(.12,.2))
        partial=trial(pose(0),pose(1),.5)
        self.assertAlmostEqual(partial["points"]["clock"][1],.2+.5*(.15-.01))
        self.assertAlmostEqual(partial["points"]["clock"][0],.17)
        self.assertAlmostEqual(partial["points"]["feedback"][0],.18)

    def test_unknown_time_and_geometry_fallback(self):
        for x in [trial(pose(0),pose(1),None),trial(pose(0),pose(1),1.5),trial(pose(0),pose(1),.5,1)]:
            self.assertFalse(x["eligible"])
            self.assertEqual(x["points"]["feedback"],x["points"]["engine"])

    def test_previously_moving_other_way(self):
        q=trial(pose(0,key=1),pose(1,held=1),.7)
        self.assertFalse(q["held"])
        self.assertFalse(q["updated"])
        self.assertEqual(q["points"]["engine"],q["points"]["aligned"])

    def test_prior_identity_and_effect(self):
        self.assertEqual(gap(pose(0),pose(1,epoch=2)),"changed")
        self.assertEqual(gap(pose(0),pose(1,held=1)),"readback")
        self.assertFalse(trial(pose(0),pose(1,land=1),1)["updated"])
        self.assertFalse(trial(pose(0),pose(1,x=.26),1)["updated"])

    def test_all_samples_and_per_window(self):
        q=trial(pose(0),pose(1),1.)
        data=[]
        for start,n,x in [(0,2,.22),(5,1,.52)]:
            for j in range(n):
                a=errors(q,dict(x=x,y=.33))
                data.append(dict(session="a",start=start,residual=a,follow=dict(new=True,rejected=False,different=False)))
        report=score(data)["by_method"]["engine"]
        self.assertAlmostEqual(report["mean"],.1)
        self.assertAlmostEqual(report["window_mean"],.15)
        self.assertEqual(report["link"]["new_over"],dict(n=1,yes=1))


if __name__=="__main__":
    unittest.main()
