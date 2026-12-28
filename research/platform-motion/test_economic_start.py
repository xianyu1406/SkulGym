import unittest
from economic_start import offers, price_pair, transaction


def initial():
    return dict(seed=1,room=1,frame=0,stock=["Item|A","Item|B"],prices=[210,420],currency=["Gold"]*2,
                objectNames=["seller","seller"],objectIds=[9,7],items=["C"],gold=500,interacting=9)


class TestPrice(unittest.TestCase):
    def test_ignore_runtime_ids_and_reordering(self):
        a,b=initial(),initial()
        for key in ("stock","prices","currency","objectNames"):
            b[key].reverse()
        b["objectIds"]=[12,1]
        self.assertEqual(price_pair(a,b)["changes"],0)
        b["prices"][0]=500
        self.assertEqual(price_pair(a,b)["changes"],1)

    def test_reject_unreliable_quotes(self):
        a,b=initial(),initial()
        b["prices"]=[5]
        with self.assertRaises(ValueError):offers(b)
        with self.assertRaises(ValueError):offers(dict(a,priceFault=True))
        with self.assertRaises(ValueError):price_pair(a,dict(a,seed=2))

    def test_ambiguous_rows(self):
        a=initial()
        a["stock"]=["Item|A"]*2
        p=price_pair(a,a)
        self.assertEqual(len(p["unpaired"]),1)
        self.assertFalse(p["compared"])

    def test_purchase(self):
        a=initial()
        b=dict(a,frame=1,sampled=262143,held=2048,items=["A","C"],gold=290)
        self.assertEqual(transaction(a,b,2048)["paid"],210)
        for key,val in (("frame",4),("held",0),("sampled",1),("items",["C"]),("gold",200),("room",3)):
            self.assertIsNone(transaction(a,dict(b,**{key:val}),2048))
        self.assertIsNone(transaction(dict(a,interacting=0),b,2048))
        self.assertIsNone(transaction(dict(a,objectIds=[9,9]),b,2048))
