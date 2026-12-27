import unittest
from horizontal_response import Body, Estimator, Response, summarize


def frame(t,**changes):
    r=Body(t,1,2,"alpha","mode",2,2,True,True,False,False,False,t/12,0.,True)
    return r._replace(**changes)


class HistoryTests(unittest.TestCase):
    def test_neutral_then_move(self):
        m=Estimator()
        self.assertRaises(RuntimeError,m.predict)
        m.observe(frame(0))
        p=m.predict()
        self.assertEqual(p["prior"],.7)
        self.assertEqual(p["ages"],0)
        m.observe(frame(1,mask=18))
        p=m.predict()
        self.assertAlmostEqual(p["prior"],.8)
        self.assertEqual(p["ages"],1)
        self.assertEqual(p["nav_count"],0)
        m.observe(frame(2,held=18,ground=False))
        self.assertEqual(m.predict()["nav_count"],1)
        self.assertEqual(m.predict()["ages"],0)
        self.assertAlmostEqual(m.predict()["predictions"]["nav_base"],(1+2*.8)/3)

    def test_zero_is_not_a_speed(self):
        m=Estimator()
        for t in range(24):
            m.observe(frame(t,x=0))
        p=m.predict()
        self.assertEqual(len(m.response.speeds["alpha"]),0)
        self.assertEqual(p["ages"],6)
        self.assertAlmostEqual(p["prior"],1.4/8)
        self.assertAlmostEqual(p["inverse"],7.4/8)

    def test_breaks_and_ambiguity(self):
        for edit in (dict(tick=2),dict(version=3),dict(room=2),dict(actor="b"),dict(action="x"),
                     dict(held=0),dict(wall=True),dict(ceiling=True),dict(valid=False),dict(ground=False),
                     dict(evade=True)):
            m=Estimator()
            m.observe(frame(0))
            m.observe(frame(1)._replace(**edit))
            p=m.predict()
            with self.subTest(edit=edit):
                self.assertEqual(p["ages"],0)
                self.assertEqual(len(set(p["predictions"].values())),1)
        m=Estimator()
        m.observe(frame(0,mask=66))
        m.observe(frame(1,held=66))
        self.assertEqual(m.predict()["ages"],0)
        self.assertRaises(ValueError,m.observe,frame(1))

    def test_two_histories(self):
        m=Estimator()
        m.observe(frame(0,mask=16,requested=False,held=1))
        m.observe(frame(1,held=16))
        p=m.predict()
        self.assertEqual(p["nav_count"],0)
        self.assertEqual(p["all_count"],1)
        self.assertAlmostEqual(p["predictions"]["nav_base"],.7)
        self.assertAlmostEqual(p["predictions"]["all_base"],2*1.4/9)

    def test_direction_and_steady(self):
        q=Response()
        q.update("skin",1,.05,False)
        self.assertAlmostEqual(q.samples[0],.6)
        self.assertFalse(q.speeds["skin"])
        q.update("skin",1,.05,True)
        self.assertAlmostEqual(q.samples[1],.6)
        q.update("skin",-1,-.05,True)
        self.assertEqual(len(q.samples),1)
        self.assertAlmostEqual(q.samples[0],1.)
        self.assertRaises(ValueError,q.update,"skin",0,.02,False)
        self.assertRaises(ValueError,q.update,"skin",1,float("nan"),False)

    def test_same_prefix_is_independent_of_the_outcome(self):
        def view(actual):
            m=Estimator()
            trace=[]
            for t in range(20):
                m.observe(frame(t,mask=18 if t==19 else 2))
                trace.append(m.predict())
            m.observe(frame(20,held=18,ground=not actual))
            return trace,m.predict()
        first,hit=view(True)
        other,miss=view(False)
        self.assertEqual(first,other)
        self.assertNotEqual(hit["predictions"],miss["predictions"])

    def test_empty_metric(self):
        q=summarize([])
        self.assertIsNone(q["after"]["first"]["metrics"]["nav_move"]["score"])


if __name__=="__main__":
    unittest.main()
