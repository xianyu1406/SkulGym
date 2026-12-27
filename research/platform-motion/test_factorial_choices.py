import unittest
from factorial_choices import cube,local,summarize


class ChoiceTests(unittest.TestCase):
    def test_duplicate_and_missing(self):
        for labels,rows in [((),[]),(("m","m"),[]),(("a",),[(0,"test")]),
                            (("a",),[(0,1),(0,2)]),(("a",),[(1,1),(2,2)]),(("a",),[(0,None),(1,"a")])]:
            with self.assertRaises(ValueError):
                cube(labels,rows)
        self.assertRaises(ValueError,summarize,("a",),[("r",[(0,1),(1,2)])]*2)
        self.assertRaises(ValueError,summarize,("a",),iter([]))

    def test_nonfinite_and_empty_outcomes(self):
        for item in ((),(float("nan"),), (float("inf"),), ([],), 2.5):
            with self.assertRaises(ValueError):
                cube(("a",),[(0,item),(1,("other",))])
        self.assertEqual(cube(("a",),[(0,(7.,2)),(1,(7.,3))])[0],(7.,2))

    def test_redundant(self):
        z=local(("a","b"),[(0,"left"),(1,"right"),(2,"right"),(3,"right")])
        for x in z["components"].values():
            self.assertFalse(x["removed"])
            self.assertTrue(x["some"])
            self.assertEqual(x["changed_when_off"],[0])
            self.assertEqual(x["agreement_delta_sum"],1)

    def test_negative(self):
        z=local(("a","b","c"),[(m,int(m==1)) for m in range(8)])
        self.assertTrue(z["base_matches"])
        self.assertFalse(z["all_same"])
        self.assertLess(z["components"]["a"]["agreement_delta_sum"],0)

    def test_mutual_requirement(self):
        q=summarize(("a","b"),[("first",[(m,m==3)for m in range(4)]),
                                ("second",[(m,"equal")for m in range(4)])])
        self.assertEqual(q["unchanged"],1)
        for f in "ab":
            self.assertEqual(q["total"][f]["removal"],1)
            self.assertEqual(q["total"][f]["mean_order_agreement_total"],.5)

    def test_different_actions_same_agreement(self):
        z=local(("a","b"),[(0,"a"),(1,"b"),(2,"c"),(3,"c")])
        self.assertEqual(z["components"]["a"]["agreement_delta_sum"],0)
        self.assertTrue(z["components"]["a"]["some"])

    def test_distinct_decisions_not_repetitions(self):
        inputs=[(k,[(i,bool(i&(1<<k)))for i in range(8)])for k in range(3)]
        q=summarize(("a","b","c"),inputs)
        for f in "abc":
            self.assertEqual(q["total"][f]["any_context"],1)
            self.assertEqual(q["total"][f]["mean_order_agreement_total"],1)


if __name__=="__main__":
    unittest.main()
