import base64
import unittest
import tempfile
from pathlib import Path

import numpy as np

from prefix_context import (BASIC, BUTTONS, STRINGS, UPDATES, FEES, aggregate, compare_prefix, contrast,
                            phases, decode, encode, clock, avg)


def subject():
    return {k:np.ones(6) for k in (*BASIC, *BUTTONS, *STRINGS, *UPDATES, "chapter")}


def meter(delta):
    return dict(gap=np.array(delta), **{k:np.array(delta) / (len(FEES)-1) for k in FEES[1:]})


class PrefixControl(unittest.TestCase):
    def test_first_difference(self):
        a = subject()
        b = subject()
        b["x"][3] = 10
        b["physics"][4] = 2
        b["requested"][5] = 0
        b["map"][1] = 23
        b["chapter"][0] = a["chapter"][0] = 0
        out, fields = compare_prefix(a,b)
        self.assertEqual(fields["x"],3)
        self.assertEqual([v["n"] for v in out.values()],[5,4,3,1,1,0])

    def test_names_not_local_identifiers(self):
        common = {"":0}
        self.assertEqual(encode(np.array([1.,2.,1.]), {1:"a",2:"b"}, common).tolist(), [1,2,1])
        self.assertEqual(encode(np.array([2.,1.,2.]), {1:"b",2:"a"}, common).tolist(), [1,2,1])
        with self.assertRaises(ValueError):
            encode(np.array([2.5]), {1:"a",2:"b"}, common)

    def test_segment(self):
        phases0, number = phases(np.array([1,1,1,2,1,1,1,1]), (2,3))
        self.assertEqual(number.tolist(),[1,1,1,2,3,3,3,3])
        self.assertEqual(phases0.tolist(),[0,0,1,0,0,0,1,2])

    def test_overlap(self):
        a = aggregate([[1,1,2,3,0]],meter([1,1,2,3,100]))
        b = aggregate([[1,2,2,2,4]],meter([2,3,3,3,101]))
        u = contrast(a,b,"wide")
        self.assertAlmostEqual(u["mass"],.4)
        self.assertAlmostEqual(u["delta"]["gap"],1)
        self.assertEqual(u["before"]["missing"],1)
        self.assertEqual(u["before"]["exclusive"],1)
        self.assertEqual(u["after"]["exclusive"],1)
        self.assertEqual(u["bins"],2)

    def test_incomplete_fields(self):
        z = aggregate([[0,1], [0,1], [0,0]],meter([1,1]))
        s = contrast(z,z,"context")
        self.assertEqual(s["mass"],0)
        self.assertEqual(s["delta"],{})

    def test_decomposition(self):
        a = dict(before=np.array([0.,14.]),end=np.array([10.,30.]),work=np.array([10.,16.]),
                 reading=np.array([2.,3.]),planning=np.array([2.,2.]),journal=np.array([1.,1.]))
        u = clock(a, 1000000)
        self.assertEqual(avg(u)["gap"], 15)
        self.assertEqual(avg(u,0),{"n":0})
        self.assertEqual(avg(u)["issue_to_end"], 7.5)
        with self.assertRaises(ValueError):
            clock(dict(a,work=np.ones(2)),1000000)

    def test_wire(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/"text"
            line = "3\t"+base64.b64encode("floor".encode()).decode()+"\n"
            f.write_text(line,encoding="utf8")
            self.assertEqual(decode(f), {0:"",3:"floor"})
            f.write_text(line+line,encoding="utf8")
            with self.assertRaises(ValueError):
                decode(f)


if __name__ == "__main__":
    unittest.main()
