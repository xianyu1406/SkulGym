import csv
from pathlib import Path
import struct
import tempfile
import unittest

from actuation import Context,Estimator,score
from actuation_trace import Record,FIELDS,run_stream,response,stream,analyze,validate_shape,KNOWN


def ch(actor="a",mode="m",age=1):
    return Context(actor,mode,age,False,"unknown")


def entry(t, **kwargs):
    row = Record(t,1,1,"a","m",1,1,0,0,KNOWN,0,1,0,0.,10.)
    return row._replace(**kwargs)


def replay(rows):
    tape = bytearray(4*(max(row.tick for row in rows)+1))
    for r in rows:
        struct.pack_into("<I",tape,4*r.tick,r.mask)
    return run_stream(rows,{(1,1):"layout"},bytes(tape),"a"*64)


class OnlineTests(unittest.TestCase):
    def test_censor_and_order(self):
        z=Estimator()
        self.assertRaises(RuntimeError,z.resolve,None)
        a=z.forecast(ch())
        self.assertRaises(RuntimeError,z.forecast,ch())
        self.assertRaises(ValueError,z.resolve,0)
        z.resolve(None)
        self.assertEqual(z.updated,0)
        self.assertFalse(any(z.tables))
        self.assertEqual(a,z.forecast(ch()))

    def test_nested_reference_and_weights(self):
        z=Estimator()
        z.forecast(ch())
        z.resolve(False)
        self.assertAlmostEqual(z.forecast(ch())["nested"],2*(1.4/3)/3)
        z.resolve(True)
        self.assertAlmostEqual(z.forecast(ch("2"))["nested"],(1.4+1)/(.92+1+2))
        z.resolve(True)
        self.assertAlmostEqual(z.forecast(ch("3","new"))["nested"],.70)
        z.resolve(None)
        for i in range(1000):
            label = bool(i%2)
            p = z.forecast(ch("x",str(label)))
            self.assertTrue(all(0<v<=1 for v in p.values()))
            z.resolve(label)
        self.assertAlmostEqual(sum(z.weights),1.)
        self.assertLess(z.weights[0],z.weights[1])
        self.assertLess(z.forecast(ch("x","False"))["mixture"],.2)

    def test_no_magic_names(self):
        def predictions(k):
            z=Estimator()
            rates=[]
            for i in range(60):
                rates.append(z.forecast(ch(str(i%5)+k,k+str(i%2),1+i%6)))
                z.resolve(bool(i%2))
            return rates
        self.assertEqual(predictions("room"),predictions("任意"))

    def test_invalid_inputs(self):
        self.assertRaises(ValueError,Estimator,-1)
        self.assertRaises(ValueError,Estimator,float("nan"))
        self.assertRaises(ValueError,ch,"a","b",0)
        self.assertRaises(ValueError,ch,"")
        self.assertRaises(ValueError,score,[],"assume",2)

    def test_scores(self):
        rows=[dict(predictions=dict(mixture=p),departed=y,later=l)
              for p,y,l in [(.1,False,"departed"),(.2,True,None),(.9,None,None),(.8,False,"stayed_61")]]
        z=score(rows,"mixture")
        self.assertEqual([z[k]for k in ("n","unknown","caught","missed","delayed","false")],[3,1,1,1,1,1])
        self.assertAlmostEqual(z["brier"],(.01+.64+.64)/3)
        self.assertIsNone(score([],"mixture")["brier"])


class AdapterTests(unittest.TestCase):
    def test_event_boundaries(self):
        a=entry(0,mask=16)
        b=entry(1,held=16)
        self.assertEqual(response(a,b),(False,"stayed"))
        self.assertEqual(response(a,b._replace(ground=0)),(True,"departed"))
        for change in (dict(ceiling=1),dict(tick=2),dict(version=2),dict(head="b"),
                       dict(sampled=0),dict(held=18),dict(y=.07),dict(actorReady=0),
                       dict(inputLock=1),dict(shownHp=0),dict(room=2)):
            self.assertIsNone(response(a,b._replace(**change))[0])

    def test_late_and_retries(self):
        a=[entry(0,mask=16),entry(1,held=16),entry(2,ground=0)]
        self.assertEqual(replay(a)["events"][0]["later"],"departed")
        a[2]=entry(2,mask=16)
        r=replay(a)
        self.assertEqual(r["eligible"],2)
        self.assertEqual(r["events"][0]["later"],"another_input")
        self.assertEqual(r["updates"],1)
        self.assertEqual(r["events"][1]["status"],"gap")
        a[2]=entry(2,mask=16,ground=0)
        self.assertEqual(replay(a)["events"][0]["later"],"departed")

    def test_information_order(self):
        x=[entry(0,mask=16),entry(1,held=16),entry(2,mask=16),entry(3,held=16)]
        y=x[:-1]+[entry(3,held=16,ground=0)]
        r,u=replay(x),replay(y)
        self.assertEqual([z["predictions"]for z in r["events"]],[z["predictions"]for z in u["events"]])
        self.assertNotEqual(r["events"][1]["departed"],u["events"][1]["departed"])
        self.assertEqual(r["events"][1]["prior"],"stayed")
        self.assertEqual(r["events"][1]["age"],3)
        v=replay([entry(0,mask=16),entry(2,mask=16),entry(3,held=16)])
        self.assertTrue(v["events"][1]["first"])
        self.assertEqual(v["events"][1]["prior"],"unknown")
        self.assertEqual(v["events"][1]["age"],1)

    def test_omit_uncontrolled_jumps(self):
        a=[entry(0,mask=16,requested=0),entry(1,mask=16,held=16),
           entry(2,mask=16,ground=0),entry(3,mask=16+64),entry(4,mask=16,inputLock=1),
           entry(5,mask=16,ceiling=1)]
        r=replay(a)
        self.assertEqual((r["total"],r["eligible"]),(3,0))

    def test_duplicate_tick_and_command_mismatch(self):
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/"input.tsv"
            for test in ([entry(0,mask=1)],[entry(0),entry(0)],[entry(0,y=float("nan"))]):
                with f.open("w",encoding="utf8",newline="")as g:
                    w=csv.writer(g,delimiter="\t");w.writerow(FIELDS);w.writerows(test)
                with self.assertRaises(ValueError):
                    list(stream(f,b"\0"*4))

    def test_legacy_unused_duplicate_field(self):
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/"input.tsv"
            def contents(name):
                with f.open("w",encoding="utf8",newline="")as g:
                    w=csv.writer(g,delimiter="\t")
                    w.writerow([*FIELDS,"left",name])
                    w.writerow([*entry(0),0,1])
                return list(stream(f,b"\0"*4))
            self.assertEqual(contents("left"),[entry(0)])
            self.assertRaises(ValueError,contents,"mask")

    def test_split_and_suffix(self):
        self.assertRaises(ValueError,validate_shape,dict(groups={"first":["a"],"second":["a"]},source={"a":{}}))
        a=replay([entry(0,mask=16),entry(1,held=16)])
        b=replay([entry(0,mask=16,head="b"),entry(1,held=16,head="b")])
        b["events"][0]["layout"]="other"
        r={"discovery":["a"],"other":["b","c"],"same":[],"prior_outside":[]}
        rows,q=analyze(dict(a=a,b=b,c=b),r)
        self.assertEqual(q["both_unseen"]["metrics"]["nested"]["n"],2)
        self.assertEqual(q["input_prefix_once"]["metrics"]["mixture"]["n"],1)
        self.assertFalse(rows[0]["new_actor"])


if __name__=="__main__":
    unittest.main()
