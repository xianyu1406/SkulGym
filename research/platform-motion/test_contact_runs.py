import unittest
from contact_runs import boundary, changes, contacts, flights, describe, summary, exact


def row(t,**kwargs):
    v=dict(tick=t,room=1,version=1,head="unit",held=1,mask=1,actorReady=True,inputLock=False,
           sampled=262143,ground=t in (0,9),ceiling=t in (3,4,5),requested=True,actor=7,
           x=float(t), y=3., vy=0., vx=1., goalX=5.,goalY=1.,damageTaken=0.,dt=.01,to=3)
    v["from"]=2 if t==0 else 3 if t==9 else -1
    return dict(v,**kwargs)


class Tests(unittest.TestCase):
    def test_sustained_is_not_three_contacts(self):
        rows=[row(t) for t in range(10)]
        g=contacts(rows)
        self.assertEqual(len(g),1)
        self.assertAlmostEqual(g[0]["dt"],.03)
        self.assertTrue(g[0]["rise"])
        self.assertEqual(g[0]["length"],3)
        self.assertEqual(g[0]["t"],3)
        r=flights(dict(enumerate(rows)),10)
        self.assertEqual(r["spans"][0]["original_at"],9)
        self.assertEqual(summary(r["spans"])["twice"],0)

    def test_starting_during_existing_contact(self):
        rows=[row(t,ceiling=t<2)for t in range(3)]
        r=contacts(rows)
        self.assertEqual(len(r),1)
        self.assertFalse(r[0]["rise"])
        self.assertFalse(r[0]["trailing"])
        self.assertTrue(contacts(rows[:2])[0]["trailing"])

    def test_cleared_for_three_controls(self):
        for start in (5,6,9):
            seq=[row(t,ceiling=t in (1,2,start)) for t in range(10)]
            q=describe(seq,3,2)
            self.assertEqual(q["rises"],2)
            self.assertEqual(q["again3"],int(start>=6))
            self.assertEqual(q["again6"],int(start>=9))

    def test_one_switch_many_ticks(self):
        seq=[row(t,to=4 if t>=3 else 3,actor=11 if t>=3 else 7) for t in range(10)]
        summary0=describe(seq,3,2)
        self.assertEqual(summary0["goal_steps"],6)
        self.assertEqual(summary0["switched"],1)
        self.assertEqual(summary0["shift"][0]["label"],"both")
        self.assertEqual(summary0["original_at"],9)
        self.assertIsNone(summary0["current_at"])

    def test_gap_and_same_support(self):
        rows=[row(0),row(1,actor=0,to=7),row(2,to=7,actor=9),row(3,to=7,actor=8),
              row(4,requested=False),row(5,to=3,actor=7),row(6,to=4,actor=7)]
        v=changes(rows)
        self.assertEqual([s["label"]for s in v],["unknown","new_actor","same_actor"])
        self.assertEqual([s["t"]for s in v],[1,3,6])

    def test_transitions_are_unobserved(self):
        for key,value,stop in [("version",2,"version"),("room",8,"room"),("head","other","head"),
                                ("inputLock",True,"cannot_act"),("held",2,"input"),("sampled",0,"input")]:
            hist={j:row(j) for j in range(10)}
            hist[4][key]=value
            self.assertEqual(boundary(hist[3],hist[4]),stop)
            data=flights(hist,10)["spans"]
            self.assertEqual(data[0]["stop"],stop)
            self.assertEqual(data[0]["through"],3)
            self.assertEqual(data[0]["touches"],[])
            with self.assertRaises(ValueError):
                contacts([hist[3],hist[4]])

    def test_separate_flights(self):
        hist={t:row(t) for t in range(14)}
        v=flights(hist,14)["spans"]
        self.assertEqual([s["stop"] for s in v],["land","end"])
        self.assertEqual(v[-1]["group"],"same")
        self.assertEqual(v[0]["through"]+v[1]["through"],13)
        self.assertEqual(summary(v)["observed_landings"],1)
        self.assertIsNone(v[1]["landing"])

    def test_empty_goal_requires_no_request(self):
        import csv, tempfile, struct
        from pathlib import Path
        from contact_runs import read_segment
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            p.joinpath("actions.bin").write_bytes(struct.pack("<I",1))
            for active in (0,1):
                r=row(0,goalX="",goalY="",requested=active)
                with p.joinpath("steering.tsv").open("w",encoding="utf8",newline="")as f:
                    data=csv.DictWriter(f,delimiter="\t",fieldnames=list(r))
                    data.writeheader()
                    data.writerow({k:int(v)if type(v)is bool else v for k,v in r.items()})
                if active:
                    with self.assertRaises(ValueError):
                        read_segment(p)
                else:
                    self.assertIsNone(read_segment(p)[0][0]["goalX"])

    def test_old_window(self):
        e=dict(tick=0,through=9,source=2,goal=3,roof=3,no_request=0,later_goal_changes=0,
               via=[[9,3]],goal_at=9,why_stop="end",chosen=3,proposal=4)
        hist={t:row(t)for t in range(10)}
        self.assertEqual(exact(hist,e)["rises"],1)
        with self.assertRaises(ValueError):
            exact(hist,dict(e,roof=1))

    def test_absent_roof_and_sparse(self):
        hist={t:row(t,ceiling=False) for t in range(10)}
        del hist[6]
        v=flights(hist,10)
        self.assertEqual(v["ignored"]["missing"],2)
        self.assertEqual(v["spans"][0]["contact"],[])
        self.assertEqual(v["spans"][0]["stop"],"missing")


if __name__=="__main__":
    unittest.main()
