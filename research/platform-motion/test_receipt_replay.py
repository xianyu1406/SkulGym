import tempfile
import unittest
import struct
from pathlib import Path
from receipt_replay import STRUCT, write, verify, review, begins
from test_locked_guides import data


def sample():
    frames,obs,requests,_=data()
    for i,r in enumerate(frames):
        r.update(fight=False,actor=0)
        obs[i].update(tick=i,room=r["room"],version=r["version"],mask=r["key"],held=r["held"],proposedMask=r["key"])
    return frames,obs,requests


class ReceiptReplay(unittest.TestCase):
    def test_checked_clock(self):
        a,b,c=sample()
        self.assertTrue(begins(a[0],b[0]))
        self.assertEqual(review(a,b,c,0),(6,"offer"))
        for row in a[9:]:
            row["drop"]=1
        self.assertEqual(review(a,b,c,0),(6,"offer"))

    def test_superseded(self):
        for field,value,stop in (("key",16,"action"),("held",2,"readback"),("floor",4,"left_origin"),
                                 ("player",999,"discontinuous"),("drop",1,"applied")):
            a,b,c=sample()
            a[3][field]=value
            self.assertEqual(review(a,b,c,0),(3,stop))

    def test_owner_lost(self):
        a,b,c=sample()
        b[3]["to"]=9
        self.assertEqual(review(a,b,c,0),(3,"new_plan"))
        del b[3]
        self.assertEqual(review(a,b,c,0),(3,"missing_owner"))

    def test_readback(self):
        a,b,c=sample()
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/"in"
            write(file,a,b,c)
            self.assertEqual(file.stat().st_size,16+STRUCT.size*len(a))
            res=Path(tmp)/"out"
            res.write_bytes(b"SGOFFER2"+struct.pack("<6i",0,6,9,-1,1,1))
            z=verify(res,(a,b,c))
            self.assertEqual(z["totals"]["offer"],1)
            res.write_bytes(b"SGOFFER2"+struct.pack("<6i",0,5,9,-1,1,1))
            with self.assertRaises(ValueError):
                verify(res,(a,b,c))


if __name__ == "__main__":
    unittest.main()
