from pathlib import Path
import tempfile
import unittest
from jump_witness import (binary, choices, classify, link_event, flight, HEADER, SAMPLE, FOOTER,
                          FIELDS, COUNTERS, SIGNALS, measures, flag)


def frame(i, key=0, held=0, solid=True):
    a=dict.fromkeys(FIELDS,0)
    form=sum(1<<SIGNALS.index(k) for k in ("valid","capacity","seen"))
    a.update(t=i,room=1,player=5,form="demo",version=2,sampled=262143,x=1.,y=0.,left=-3.,right=3.,
        roof=False,wall=False,locked=False,kind=-1,epoch=1,key=key,held=held,used=0,capacity=1,
        meta=form+(2 if solid else 0),prior=-1,permit=-1,remaining=-1,floor=7 if solid else -2)
    return a


def flat():
    rows=[frame(0,16),frame(1,0,16,False),frame(2,solid=False),frame(3),frame(4)]
    for row in rows[1:]:
        row.update(ground_jump=1,kind=0,impulse=10.)
    rows[3]["land"]=rows[4]["land"]=1
    return rows


class CheckEvents(unittest.TestCase):
    def test_plain(self):
        case=classify(flat(),0)
        self.assertTrue(case["instant"] and case["expected"] and case["accepted"])
        self.assertEqual(case["followup"]["first"],3)
        self.assertEqual(case["followup"]["stable"],1)
        self.assertTrue(case["followup"]["same"])
        self.assertEqual(measures([case])["single"]["n"],1)

    def test_end_and_gap(self):
        rows=flat()
        self.assertEqual(link_event(rows[:1],0)[0],"end")
        rows[1]["held"]=0
        self.assertEqual(link_event(rows,0)[0],"readback")
        rows[1]["player"]=6
        self.assertEqual(link_event(rows,0)[0],"player")
        rows[1]["epoch"]=8
        self.assertEqual(link_event(rows,0)[0],"epoch")
        rows[1]["room"]=2
        self.assertEqual(link_event(rows,0)[0],"room")

    def test_nonunique_and_delayed(self):
        rows=flat()
        rows[1]["air_jump"]=1
        self.assertEqual(link_event(rows,0)[0],"multiple")
        rows[1].update(air_jump=0,ground_jump=0)
        self.assertEqual(link_event(rows,0)[:2],("ground_jump",2))
        rows[2]["key"]=16
        self.assertEqual(link_event(rows,0)[1],2)
        rows[2]["ground_jump"]=0
        self.assertEqual(link_event(rows,0)[0],"replaced")

    def test_interruption_and_surface(self):
        rows=flat()
        rows[2]["key"]=16
        rows[3].update(held=16,air_jump=1)
        rows[4]["air_jump"]=1
        case=classify(rows,0)
        self.assertEqual(case["followup"]["later_event"],1)
        self.assertEqual(measures([case])["single"]["n"],0)
        rows[3]["version"]=3
        self.assertIsNone(flight(rows,0,1)["same"])
        rows[3]["form"]="other"
        self.assertEqual(flight(rows,0,1)["reason"],"form")

    def test_table_integrity(self):
        rows=flat()
        raw=HEADER.pack(b"SGJUMP03",1000000)
        for a in rows:
            raw+=SAMPLE.pack(*(a[k] for k in FIELDS))
        raw+=b"\xff"*4+FOOTER.pack(5,1,*(rows[-1][k] for k in COUNTERS),0,10.,0)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"demo.bin"
            p.write_bytes(raw)
            meta={}
            v=list(binary(p,meta))
            self.assertEqual(meta["n"],5)
            self.assertTrue(flag(v[0],"ground"))
            self.assertFalse(flag(v[1],"ground"))
            for error in (raw[:-2],raw+b" ",b"NOTATYPE"+raw[8:]):
                p.write_bytes(error)
                with self.assertRaises(ValueError):
                    list(binary(p,{}))

    def test_solver_edge(self):
        a=frame(0)
        a.update(prior=0,remaining=1,permit=1)
        plan=dict(body=dict(airLeft=1,floor=0,canDash=False,dashLeft=0,facing=1),
                  form="demo",prior=0,t=0,life=dict(canJump=1),geometry=dict(version=2,decks=[dict(thin=True)]),
                  result=dict(valid=1,calls=27,base=0,selected=0),options=dict(inc=dict(path=1)))
        self.assertEqual(choices(a,plan)["drop"],1)
        a.update(prior=16,held=16,permit=0)
        plan["life"]["canJump"]=0
        plan["prior"]=16
        plan["result"]["calls"]=9
        with self.assertRaises(ValueError):
            choices(a,plan)
        plan["options"]["inc"]["path"]=0
        self.assertEqual(choices(a,plan)["held_previous"],1)
        plan["body"]["airLeft"]=0
        with self.assertRaises(ValueError):
            choices(a,plan)


if __name__=="__main__":
    unittest.main()
