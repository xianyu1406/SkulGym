import struct
import unittest
import numpy as np
import bundle_trial as c


def generate(points):
    raw=np.zeros(10,dtype=c.peak_phase.DT)
    raw["wall"]=np.arange(10)*100
    raw["private"][:4]=50*c.MIB
    raw["private"][4:]=114*c.MIB
    header=b"SGLOAD01"+struct.pack("<q",10000)
    series=b""
    stamp=[]
    for i,err,ids in points:
        stamp.append(dict(index=i,end=i*100+3))
        series+=struct.pack("<iiqi",i,err,100*i+4,len(ids))
        series+=struct.pack("<"+"i"*len(ids),*ids)+struct.pack("<q",100*i+55)
    return header+series+struct.pack("<ii",len(points),10),10000,raw,stamp


def context():
    return dict(map=[1,0],room=[4,4],fixed=[2,3],fixedAfter=[3,3])


class TestMembership(unittest.TestCase):
    def test_coverage_and_overlap(self):
        args=generate([(i,0,(-2,3) if i<5 else (-3,2)) for i in range(10)])
        result=c.membership(c.read_samples(*args),args[2],10000,context())
        self.assertTrue(result["usable"])
        self.assertEqual(result["transitions"],[dict(mark=5,tick=1,added=2,removed=2,count=2)])
        e,=result["extreme"]
        self.assertFalse(e["same"])
        self.assertTrue(e["adjacent"])
        self.assertEqual(e["change"],64*c.MIB)

    def test_finite_horizon(self):
        args=generate([(0,0,(1,)),(4,0,(1,)),(8,0,(1,3))])
        result=c.membership(c.read_samples(*args),args[2],10000,context())
        self.assertIsNone(result["extreme"][0]["adjacent"])

    def test_missing_is_not_absence(self):
        for v in (0,1):
            args=generate([(0,v,()),(4,v,())])
            result=c.membership(c.read_samples(*args),args[2],10000,context())
            self.assertFalse(result["usable"])
            self.assertIsNone(result["extreme"][0]["same"])
            self.assertIsNone(result["extreme"][0]["nearby"])

    def test_invalid(self):
        for case in [[(0,3,(2,))],[(0,0,(3,3))],[(0,0,(0,))],[(0,0,(3,1))]]:
            with self.assertRaises(RuntimeError):
                c.read_samples(*generate(case))
        blob,hz,row,z=generate([(0,0,(7,))])
        for raw in (blob[:-4],blob+b"\0",b"notvalid"+blob[8:]):
            with self.assertRaises(RuntimeError):
                c.read_samples(raw,hz,row,z)
        with self.assertRaises(RuntimeError):
            c.read_samples(blob,hz,row,[dict(index=1,end=110)])
