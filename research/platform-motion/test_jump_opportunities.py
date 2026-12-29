import unittest
from jump_opportunities import classify,summarize
from air_handover import FULL


def row(t,on=True,alt=False):
    return dict(tick=str(t),room="4",version="9",head="a",actorReady="1",inputLock="0",sampled=str(FULL),
       ground=str(int(on)),jump="0",mask="16" if not t else "0",held="0" if not t else "16",x="2",y="1",
       vy="0",air=str(int(alt)),ceiling="0",**{"from":"1"})


class NormalBody(unittest.TestCase):
    def test_ground(self):
        a=row(0);b=row(1,False);b.update(y="1.20",vy="12.0")
        v=classify(0,[16,0],{0:a,1:b})
        self.assertTrue(v["depart"]);self.assertEqual(v["status"],"lift");self.assertEqual(v["access"],0)
        b.update(y="1",vy="0",ground="1")
        self.assertEqual(classify(0,[16,0],{0:a,1:b})["status"],"not_up")
    def test_air(self):
        a=row(0,False);b=row(1,False,True);b.update(y="1.2",vy="10")
        self.assertEqual(classify(0,[16,0],{0:a,1:b})["status"],"air_rise")
        b.update(air="0")
        self.assertEqual(classify(0,[16,0],{0:a,1:b})["status"],"air_other")
    def test_thin(self):
        a=row(0);a.update(mask="24")
        b=row(1,False);b.update(held="24",y=".75",vy="-14")
        self.assertEqual(classify(0,[24,0],{0:a,1:b})["status"],"descending")
    def test_censored(self):
        a=row(0);b=row(1)
        self.assertEqual(classify(0,[16],{0:a})["status"],"end")
        self.assertEqual(classify(0,[16,0],{0:a})["status"],"gap")
        self.assertEqual(classify(0,[16|64,0],{})["status"],"other_buttons")
        b["held"]="0";self.assertEqual(classify(0,[16,0],{0:a,1:b})["status"],"unconfirmed")
        b.update(held="16",head="b");self.assertEqual(classify(0,[16,0],{0:a,1:b})["status"],"form")
    def test_baseline_and_variant_have_different_tables(self):
        from pathlib import Path
        from unittest.mock import patch
        import jump_opportunities as j
        baseline=Path("baseline.tsv")
        experiment=Path("new.tsv")
        table={baseline:[{"chosen":"8"}],experiment:[{"oldId":"8","newId":"9"}]}
        def check_order(snapshot,reference,run):
            self.assertEqual(reference["chosen"],run["oldId"])
            self.assertNotEqual(reference["chosen"],run["newId"])
            return {"t":0}
        with (patch.object(j,"table",side_effect=lambda name:table[name]),
              patch.object(j,"read_tape",return_value=[{}]),
              patch.object(j,"responses",return_value={"examples":[]}),
              patch.object(j,"digest",return_value="sample"),
              patch.object(j,"summarize",return_value={}),
              patch.object(j,"reconcile",side_effect=check_order)):
            self.assertEqual(j.analyze(Path("demo"),experiment,baseline)["data"],[{"t":0,"observed":None}])
            table[baseline].append({"chosen":"10"})
            with self.assertRaises(ValueError):
                j.analyze(Path("demo"),experiment,baseline)
    def test_cold(self):
        q=summarize([])
        self.assertEqual(q["n"],0);self.assertEqual(q["landing_time"]["n"],0)
if __name__=="__main__":unittest.main()
