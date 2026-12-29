import unittest
from actuation_fit import Rates,measures,materialize,cross_validate,casewise,logistic_score


def sample(case,order,level=False,y=1):
    x=dict.fromkeys(("phase ground prior_jump moving moving_change guard invulnerable available "
                     "ceiling wall horizontal vertical request_down remaining known_ground thin dt").split(),0.)
    x.update(blocked=level,state="a" if order%2 else "b",phase=order/10.)
    return dict(x=x,case=case,t=order,y=y)


def panel(case):
    return [sample(case,j,j%3==0,j%2)for j in range(8)]


class Decisions(unittest.TestCase):
    def test_empty_and_shrinkage(self):
        q=Rates();x=sample("a",2)["x"]
        self.assertEqual(q.predict(x)["joint"],.5)
        q.consume(x,0)
        self.assertLess(q.predict(x)["joint"],q.predict(x)["blocked"])
        self.assertEqual(q.predict(dict(x,state="unseen"))["mode"],q.predict(x)["rate"])
        with self.assertRaises(ValueError):q.consume(x,2)

    def test_counts(self):
        q=measures([(0.,0),(1.,1),(.2,1),(.5,0)])
        self.assertEqual([q[k]for k in ("kept_failure","kept_success","rejected_success","rejected_failure")],[1,1,1,1])
        self.assertGreater(q["logloss"],0)
        self.assertEqual(measures([]),{"n":0})
        with self.assertRaises(ValueError):measures([(1.1,0)])

    def test_future_control_masks_are_not_features(self):
        a=sample("a",1)["x"];b=dict(a,future_response=not a["ground"],id=1000,skill_name="unknown")
        self.assertEqual(materialize(a),materialize(b))
        self.assertEqual(Rates.keys(a),Rates.keys(b))

    def test_online_order(self):
        a,b=panel("a"),panel("b")
        old=casewise(a,b)
        b[2]["y"]=1
        now=casewise(a,b)
        self.assertEqual(old["weights"],now["weights"])
        self.assertEqual(old["rows"][2]["scores"],now["rows"][2]["scores"])
        self.assertNotEqual(old["rows"][3]["scores"]["online_rate"],now["rows"][3]["scores"]["online_rate"])
        with self.assertRaises(ValueError):
            casewise(a,list(reversed(b)))

    def test_isolated_saves(self):
        q=cross_validate([panel("a"),panel("b"),panel("c")])
        for part in q["folds"]:
            self.assertNotIn(part["validation"],part["training"])
            self.assertEqual(part["rows"][0]["scores"]["online_joint"],.5)
            self.assertTrue(0<logistic_score(part["weights"],dict(sample("other",1)["x"],state="rare"))<1)
        with self.assertRaises(ValueError):
            cross_validate([panel("a"),panel("a")])


if __name__=="__main__":
    unittest.main()
