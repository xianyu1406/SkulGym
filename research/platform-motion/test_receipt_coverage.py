import csv
import io
import struct
import unittest

from receipt_coverage import EXPECTED, buttons, coverage, verify


def row(t, key=0, held=0, **kw):
    data=dict(tick=t,room=1,sampled=262143,held=held,mask=key,width=.15,height=.6,
              head="f",action="",ground=1,ceiling=0,y=0,inputLock=0,actorReady=1,shownHp=50,
              transformed=0,motorValid=1,chance=.7,updateCount=0,departureCount=0,
              departed=0,still=0,unconfirmed=0)
    data.update(kw)
    return data


def reader(series, fields=EXPECTED):
    stream=io.StringIO()
    w=csv.DictWriter(stream,delimiter="\t",fieldnames=fields)
    w.writeheader()
    w.writerows(series)
    stream.seek(0)
    return csv.DictReader(stream,delimiter="\t")


class TraceTests(unittest.TestCase):
    def test_tape_limits(self):
        for v in [b"",b"a",struct.pack("<I",3),struct.pack("<I",12),struct.pack("<I",1<<18)]:
            self.assertRaises(ValueError,buttons,v)
        self.assertEqual(buttons(struct.pack("<II",16,98)),[16,98])

    def test_sparse_border(self):
        q=coverage([0,16,16,0,24,0,80,0,16],{0,1,2,4,5,6,7,8})
        self.assertEqual(q["pairs"],2)
        self.assertEqual(q["rising"],4)
        self.assertEqual(q["missing_next"],[3])
        self.assertEqual(q["last_pending"],1)
        self.assertFalse(q["unpaired"])

    def test_missing_response_including_a_held_key(self):
        rows=[row(0),row(1,16),row(2,16,16,ground=0,departed=1,departureCount=1,updateCount=1,chance=13/15)]
        self.assertRaises(ValueError,verify,[0,16,16,0],reader(rows))
        r=verify([0,16,16,0],reader(rows),inventory=True)
        self.assertEqual(r["missing_next"],[3])
        self.assertFalse(r["certified"])

    def test_two_hierarchical_updates(self):
        events=[row(0,16),row(1,0,16,updateCount=1,still=1,chance=1.4/3*2/3),
                row(2,18,0,updateCount=1,chance=1.4/3*2/3)]
        pooled=(1.4+1)/(2+.92+1)
        nested=(2*pooled+1)/(2+.92+1)
        events.append(row(3,0,18,updateCount=2,departureCount=1,departed=1,chance=nested,ground=0))
        v=verify([16,0,18,0],reader(events))
        self.assertTrue(v["certified"])
        self.assertEqual(v["counts"],{"still":1,"departed":1})
        for k,b in dict(updateCount=1,departureCount=0,departed=0,held=0,ground=1,chance=1.,motorValid=0,
                        transformed=1,inputLock=1,shownHp=0,ceiling=1,width=0,y="nan",tick=4,mask=3).items():
            with self.subTest(k=k):
                last={**events[-1],k:b}
                self.assertRaises(ValueError,verify,[16,0,18,0],reader(events[:-1]+[last]))

    def test_unconfirmed_and_gaps(self):
        tape=[16,0,0,16,0]
        x=[row(0,16),row(1,0,0,unconfirmed=1),row(3,16),row(4,0,16,ceiling=1,unconfirmed=1)]
        r=verify(tape,reader(x))
        self.assertFalse(r["certified"])
        self.assertEqual(r["counts"],{"unconfirmed":2})
        self.assertRaises(ValueError,verify,tape,reader(x[:2]))
        self.assertRaises(ValueError,verify,tape,reader(x, [*EXPECTED,"head"]))

    def test_initial_reset_is_not_a_prediction(self):
        r=verify([0],reader([row(0,chance=0)]))
        self.assertEqual(r["uncalibrated_initial"],1)
        self.assertFalse(r["certified"])
        self.assertRaises(ValueError,verify,[16],reader([row(0,16,chance=0)]))


if __name__=="__main__":
    unittest.main()
