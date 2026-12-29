import unittest
from assignment_audit import summarize,verify_case


def sample():
    data=dict(case="id",start="s1",allocation="05",separation=10,primary=4,bound=80,observed=80,warning=False,positions=[])
    def event(t,order,state):
        rec=dict(t=t,original=1,option=3,available=True,offered=True,unit=1,sent=3 if state==1 else 1,
                 index=order,arm=state,record=None)
        if state>=0:
            rec["record"]=dict(event=state)
            for n,key in ((4,"early"),(10,"later")):
                rec["record"][key]=dict(status="complete",complete=True,first=2 if state else None,observed=n,
                        target_damage=1 if state else 0,any_damage=2.,harm=0.)
        return rec
    data["positions"]=[event(5,0,1),event(14,-1,-1),event(15,1,0),event(68,2,1),event(70,-1,-1)]
    return data


def packet(item):
    return dict(visits=[item],reference=.45,separation=10,primary=4)


class Sequential(unittest.TestCase):
    def test_windows(self):
        a=summarize(packet(sample()))
        self.assertEqual(a["total"]["n"],3)
        self.assertEqual(a["total"]["primary"][1]["events"],2)
        self.assertEqual(a["total"]["primary"][0]["times"],[5])
        self.assertEqual(a["total"]["difference"],1)
        self.assertAlmostEqual(a["total"]["weighted"],(1.1+.9+1.1)/3)
        self.assertEqual(a["counters"]["units"],1)
        self.assertIsNone(a["remove"]["s1"]["weighted"])

    def test_unmodified_control(self):
        for j,key,new in [(0,"arm",0),(1,"sent",3),(2,"sent",3),(4,"index",3),(3,"t",72)]:
            case=sample()
            case["positions"][j][key]=new
            with self.assertRaises(ValueError):verify_case(case)

    def test_missing(self):
        a=sample()
        a["positions"][2]["record"]["early"].update(status="missing",complete=False,observed=0)
        z=summarize(packet(a))
        self.assertIsNone(z["total"]["difference"])
        self.assertEqual(z["total"]["primary"][0]["censored"],1)

    def test_duplicate(self):
        q=packet(sample())
        q["visits"].append(sample())
        with self.assertRaises(ValueError):summarize(q)

    def test_zero(self):
        x=sample()
        x.update(positions=[])
        v=summarize(packet(x))
        self.assertEqual(v["counters"]["empty"],1)
        self.assertIsNone(v["total"]["difference"])
        self.assertIsNone(v["total"]["weighted"])


if __name__=="__main__":unittest.main()
