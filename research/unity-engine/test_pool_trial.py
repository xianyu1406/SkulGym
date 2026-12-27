import struct
import unittest

import numpy as np
from peak_phase import DT
from pool_trial import FIELDS, SIGNATURE, unpack, summarize, conclude
from pulse_sampling import MIB, DELTA, every, survey, triggers

HZ = 10000


def tape(n=100):
    v=np.zeros(n*5,dtype=DT)
    v["tick"]=np.arange(len(v))//5
    v["part"]=np.arange(len(v))%5
    v["wall"]=100*np.arange(len(v))
    v["private"][:7]=200*MIB
    v["private"][7:15]=328*MIB
    v["private"][15:]=264*MIB
    v["high"]=np.maximum.accumulate(v["private"])
    return v


def synthetic(t):
    flags=triggers(t)
    idx=np.flatnonzero(flags)
    a=np.zeros(len(idx),dtype=FIELDS)
    a["index"]=idx
    a["flag"]=flags[idx]
    a["persistent"]=1
    a["buffer"]=32
    a["slice"]=2
    a["collections"]=idx//15
    a["start"]=t["wall"][idx]+4
    a["end"]=a["start"]+7
    a["before"]=a["after"]=t["private"][idx]
    a["initial_high"]=a["final_high"]=t["high"][idx]
    a["rss"]=a["rss_after"]=180*MIB
    a["managed"]=32*MIB
    a["used"]=20*MIB
    a["reserved"]=a["before"]-64*MIB
    a["allocated"]=a["reserved"]-16*MIB
    a["unused"]=16*MIB
    return a


def stream(rows,m):
    return SIGNATURE+struct.pack("<q",HZ)+rows.tobytes()+struct.pack("<ii",len(rows),len(m))


class PoolTest(unittest.TestCase):
    def test_sampling_matches_trigger(self):
        a=tape()
        q=survey(a)
        self.assertEqual(q["largest_index"],7)
        self.assertTrue(q["selection"]["crest_included"])
        self.assertEqual(q["selection"]["extreme_missed"],0)
        self.assertEqual(q["selection"]["points"],14)
        self.assertEqual(q["schedules"]["300"]["private"]["fixed"]["over32"],292)
        self.assertEqual(q["schedules"]["300"]["high"]["fixed"]["over32"],0)

    def test_endpoint_and_hidden_peaks(self):
        a=tape()
        a["private"]=200*MIB
        a["high"][-1]=400*MIB
        x=every(a,5)
        self.assertEqual(x["high"]["with_ends"]["maximum"],0)
        self.assertGreater(x["high"]["fixed"]["maximum"],0)
        self.assertEqual(x["private"]["fixed"]["minimum"],200)
        self.assertEqual(survey(a)["selection"]["current_loss"],200)
        self.assertEqual(survey(a)["selection"]["high_loss"],0)

    def test_overlap_flags(self):
        a=tape()
        a["private"][8:10]=300*MIB
        f=triggers(a)
        self.assertEqual(f[0],1)
        self.assertEqual(f[7],2)
        self.assertEqual(f[8],6)
        self.assertEqual(f[9],4)
        self.assertEqual(f[10],6)
        self.assertEqual(f[15],6)
        self.assertEqual(f[20],4)
        self.assertEqual(f[21],0)
        self.assertEqual(f[300],1)

    def test_threshold(self):
        a=tape()
        a["private"][:]=200*MIB
        a["private"][1]=200*MIB+DELTA-1
        a["private"][2]=200*MIB
        a["private"][3]=200*MIB+DELTA
        a["high"]=np.maximum.accumulate(a["private"])
        self.assertEqual(list(triggers(a)[:5]),[1,0,0,2,6])
        self.assertRaises(ValueError,every,a,0)
        self.assertRaises(ValueError,triggers,a[1:])
        a["high"][4]=0
        self.assertRaises(ValueError,triggers,a)

    def test_cross_check(self):
        a=tape()
        r=synthetic(a)
        self.assertEqual(r.itemsize,128)
        rows=unpack(stream(r,a),a,HZ)
        q=summarize(rows,a,HZ)
        self.assertEqual(len(q["large_steps"]),2)
        self.assertEqual(q["max_gain"]["part"],"plan")
        self.assertEqual(q["max_gain"]["changes"]["reserved"],128*MIB)
        self.assertEqual(q["max_gain"]["changes"]["managed"],0)
        self.assertTrue(q["active"])
        self.assertEqual(len(q["max_gain"]["follow"]),5)
        self.assertEqual(q["unstable"],0)
        r["after"][1]-=MIB+1
        self.assertEqual(summarize(unpack(stream(r,a),a,HZ),a,HZ)["unstable"],1)

    def test_nothing_measured(self):
        a=tape()
        a["private"]=200*MIB
        a["high"]=200*MIB
        r=synthetic(a)
        r["reserved"]=0
        q=summarize(unpack(stream(r,a),a,HZ),a,HZ)
        self.assertFalse(q["active"])
        self.assertIsNone(q["max_gain"])
        self.assertIsNone(q["max_gain_index"])

    def test_small_unobserved_drift(self):
        a=tape()
        a["private"]=200*MIB
        a["high"]=200*MIB
        a["high"][1:]+=MIB
        r=synthetic(a)
        q=summarize(unpack(stream(r,a),a,HZ),a,HZ)
        self.assertIsNone(q["max_gain"])
        self.assertEqual(q["max_gain_index"],1)

    def test_corrupt_payload(self):
        a=tape()
        r=synthetic(a)
        blob=stream(r,a)
        for b in (b"",blob[:-1],blob+b"a",b"f"+blob[1:],stream(r[:-1],a)):
            self.assertRaises(RuntimeError,unpack,b,a,HZ)
        self.assertRaises(RuntimeError,unpack,blob,a,HZ+1)
        for k,v in dict(index=0,flag=0,initial_high=0,before=0,allocated=-1,managed=-1,after=-1,
                        final_high=10**12,collections=10000,persistent=2,rss=0,start=0,end=8000).items():
            z=r.copy()
            z[k][1]=v
            with self.subTest(field=k):
                self.assertRaises(RuntimeError,unpack,stream(z,a),a,HZ)

    def test_calibration_gate(self):
        def check(aligned=True,ratio=.01,usable=True,exitgap=0):
            rows=[dict(arm=v,data=dict(ratio=ratio,body=dict(peak=10),runtime=None if v=="control" else dict(active=usable)),
                       measurement=dict(aligned=aligned),resources=dict(peak_private=10+exitgap))
                  for v in ("control","observe","observe","control")]
            return conclude(None,dict(stage="calibrate"),rows)["extend"]
        self.assertTrue(check())
        self.assertFalse(check(aligned=False))
        self.assertFalse(check(ratio=.05))
        self.assertFalse(check(usable=False))
        self.assertFalse(check(exitgap=33))


if __name__=="__main__":
    unittest.main()
