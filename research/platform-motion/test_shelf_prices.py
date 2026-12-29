import unittest
from shelf_prices import annotate, any_success, score, both, group, unroll
from shelf_calibration import evaluate
from test_shelf_calibration import setup


def reference():
    return dict(items=["v1|A|B|Common","v2|A|B|Common","v3|A|B|Unique"],
                weights=[1.]*3, uplift=[0.]*3, shares=[1.]*20,costs=[40]*20)


def row():
    data=setup()
    for event in data[0]:
        event["chapter"]="Chapter5"
    return data[0][0],data[0][1],evaluate(*data)["cases"][0]


class PriceStudy(unittest.TestCase):
    def test_outcome_for_missing_values(self):
        self.assertIsNone(any_success([None,False]))
        self.assertTrue(any_success([True,False,None]))
        self.assertFalse(any_success([False]))
        self.assertIsNone(score(100,100,.2,None,True))
        self.assertFalse(score(100,120,.2,None,None))
        self.assertIsNone(score(100,None,.2,50,True))

    def test_four_point_charge(self):
        self.assertTrue(score(500,100,.2,24.,False))
        self.assertFalse(score(500,100,.2,24.,True))
        self.assertFalse(score(80,100,.2,47.,True))

    def test_stock_names_and_variations(self):
        x,y,r=row()
        data=annotate("slot",r,x,y,reference())
        summary=unroll([[data]])["total"]
        self.assertEqual((summary["same_name"],summary["exact"],summary["has_prior"]),(3,2,2))
        self.assertEqual(summary["price"]["total"],-60)
        self.assertEqual(summary["varying_price"]["a"],1)
        self.assertEqual(summary["varying_slot"]["a"],summary["varying_slot"]["b"])

    def test_missing_category_cost_not_free(self):
        x,y,r=row()
        m=reference()
        m["costs"][4]=0
        v=annotate("slot",r,x,y,m)
        self.assertIsNone(v["projection"]["estimate_flat"])
        self.assertEqual(group([v])["varying_price"]["missing"],1)

    def test_existing_item_excluded_by_reference(self):
        x,y,r=row()
        x["items"]=["v1"]
        x["slots"][0]="v1|A|B|Common"
        r["slots"]=1
        sample=annotate("slot",r,x,y,reference())
        self.assertTrue(sample["items"][0]["possessed"])
        self.assertEqual(group([sample])["has_prior"],1)

    def test_one_positive_does_not_require_all_known(self):
        rows=[dict(projection=dict(x=True,y=None)),dict(projection=dict(x=False,y=True))]
        self.assertEqual(both(rows,"x","y"),dict(n=1,missing=1,a=0,b=1,only_a=0,only_b=1))
        self.assertEqual(group([])["items"],0)
        x,y,r=row()
        y["seen"][3]["price"]=90
        with self.assertRaises(ValueError):
            annotate("slot",r,x,y,reference())


if __name__=="__main__":
    unittest.main()
