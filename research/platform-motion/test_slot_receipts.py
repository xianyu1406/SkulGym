import unittest
from slot_receipts import split_slots,link,summarize
from shelf_results import consider_gear


def state(item):
    return dict(items=[item],slots=[item+"|a|b|c",""],gold=50,room=1)


class SlotCheck(unittest.TestCase):
    def test_mapped(self):
        a=state("first");b=state("second");b["gold"]=30
        r=dict(id=8,room=1,t=0,price=20,slots=a["slots"],replacing=0,offer="Item|second|a|b|c")
        old=consider_gear(r,a,b)
        self.assertFalse(old["exact"])
        v=dict(t=0,id=8,article="second",wait=3,slot_check=old)
        check=link(r,v,{0:a,3:b})
        self.assertTrue(check["checked"])
        self.assertEqual(summarize([check])["exact"],1)
        r["slots"]=["first|other|b|c",""]
        self.assertFalse(link(r,v,{0:a,3:b})["checked"])

    def test_duplicate_items(self):
        original=state("rare")
        original.update(items=["rare","rare"],slots=["rare|a|b|c","rare|d|e|f"])
        self.assertEqual(split_slots(original)["slots"],["rare","rare"])
        original["items"].pop()
        with self.assertRaises(ValueError):split_slots(original)
        with self.assertRaises(ValueError):split_slots(dict(slots=["short"],items=["short"]))


if __name__=="__main__":unittest.main()
