import tempfile
from pathlib import Path
import unittest
from character_clock import HEADER, PULSE, TRAILER, classify, pulses


class Timers(unittest.TestCase):
    def test_time_bins(self):
        x=dict(has_master=True,global_dt=1/60,master=1/60)
        self.assertEqual(classify(x),"equal")
        for step,case in ((.005,"actor_slow"),(0,"local_pause"),(.033,"actor_fast")):
            self.assertEqual(classify(dict(x,master=step)),case)
        self.assertEqual(classify(dict(x,has_master=False)),"absent")
        self.assertEqual(classify(dict(x,global_dt=0,master=0)),"world_pause")
        self.assertEqual(classify(dict(x,global_dt=.005)),"world_scaled")

    def test_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"test.bin"
            def write(flags,step,fee=7):
                row=PULSE.pack(0,12,31,flags,.016,.016,step,.3 if step else 0,.3 if step else 0,*([0]*9),7)
                f.write_bytes(HEADER.pack(b"SGTIME01",10000)+row+b"\xff"*4+TRAILER.pack(1,fee))
            write(1,.005)
            end={};v=list(pulses(f,end))
            self.assertEqual(end["ticks"],7)
            self.assertTrue(v[0]["has_master"])
            self.assertFalse(v[0]["has_effect"])
            for flags,step,cost in ((0,.01,7),(1,-.1,7),(16,0.,7),(1,.01,8),(1,float("nan"),7)):
                write(flags,step,cost)
                with self.assertRaises(ValueError):list(pulses(f,{}))


if __name__=="__main__":
    unittest.main()
