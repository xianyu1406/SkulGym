import unittest
import numpy as np
import async_trial as src


def packet(entries,arm=0,failed=0):
    return src.HEADER.pack(b"SGLOAD02",1000,5,200,3,4,arm,7,len(entries),0,failed)+b"".join(
        src.ITEM.pack(*row)for row in entries)


def trace():
    x=np.zeros(10,dtype=src.peak_phase.DT)
    x["wall"]=np.arange(10,110,10)
    x["private"][:5]=100*src.MIB
    x["private"][5:]=200*src.MIB
    return x


class TestMonitor(unittest.TestCase):
    def test_separation(self):
        rows,meta=src.decode(packet([(3,7,7,0,1,6,22,30,85)]),1000,"observe")
        d=src.investigate(rows,trace(),1000,meta["ended"])
        self.assertEqual((meta["submitted"],meta["notified"],meta["nested_aliases"]),(1,1,1))
        self.assertEqual(d["windows"]["increase_64"]["pending"],1)
        self.assertEqual(d["windows"]["rest"]["pending"],5)
        self.assertEqual(d["signal"][0]["prior"],[0])

    def test_censored(self):
        rows,meta=src.decode(packet([(1,7,0,1,0,1,40,45,0)]),1000,"observe")
        self.assertEqual((meta["pending"],meta["notified"]),(1,0))
        x=src.investigate(rows,trace(),1000,meta["ended"])
        self.assertEqual(x["windows"]["increase_64"]["pending"],1)

    def test_future_notification(self):
        rows,meta=src.decode(packet([(1,7,7,0,0,1,49,52,65)]),1000,"observe")
        x=src.investigate(rows,trace(),1000,meta["ended"])
        self.assertEqual((x["signal"][0]["prior"],x["signal"][0]["adjacent"]),([],[0]))

    def test_no_forged_completion(self):
        for bad in [(1,7,7,0,0,1,10,40,11),(2,7,7,0,0,1,12,15,20),(1,7,7,0,0,1,14,35,0)]:
            with self.assertRaises(RuntimeError):src.decode(packet([bad]),1000,"observe")
        with self.assertRaises(RuntimeError):src.decode(packet([],failed=1),1000,"observe")
        with self.assertRaises(RuntimeError):src.decode(packet([])[:-1],1000,"observe")
        with self.assertRaises(RuntimeError):src.decode(packet([]),1000,"control")

    def test_control(self):
        r,meta=src.decode(packet([],1),1000,"control")
        self.assertEqual(meta["notified"],0)
        self.assertEqual(src.investigate(r,trace(),1000,200)["pending_peak"],0)
