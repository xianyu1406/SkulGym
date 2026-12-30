from collections import Counter
import struct
import tempfile
from pathlib import Path
import unittest

from observed_flight import scope, STAGE, FOOT, journal, HEADER, MOTOR, COUNTS, MODES


def entry(t,**edits):
    return dict(dict(t=t,room=1,version=1,source=1,target=2,goal=3,held=2,current=2,
                     actor=-75,fought=True,head="a",eligible=True,stage=3),**edits)


def empty_observation():
    # One honest empty proposal in a known state. Includes the negative result for each method.
    raw=HEADER.pack(1,2,3,-75,4.,5.,2,0,0,0,1,1)
    raw+=MOTOR.pack(.2,.2,.3,.01,.5,2,8,0,3,1)
    raw+=COUNTS.pack(3,0,0,0,9)+bytes([0,0])
    for _ in MODES:raw+=struct.pack("<4BiBqB",1,1,0,0,-1,0,0,0)
    return raw


def fake_data():
    binary=struct.pack("<8sq",b"SGFLST01",1000000)
    binary+=STAGE.pack(0,1,1,2,3,3,1)+empty_observation()+struct.pack("<q",38)
    binary+=STAGE.pack(1,1,-1,66,-1,7,0)+struct.pack("<q",5)
    return binary+struct.pack("<i",-1)+FOOT.pack(2,1,1,1,20,43)


class MonitorTest(unittest.TestCase):
    def test_scene_change_stops_history(self):
        for k,v in dict(room=3,head="z",version=4,source=5,target=4,actor=-85,goal=2,held=1).items():
            states=[entry(0),entry(1,**{k:v}),entry(2)]
            with self.subTest(k):
                self.assertEqual(list(scope(states)),[("open",1,False),("gap",0,False),("open",1,False)])

    def test_authority_changes(self):
        states=[None,entry(1,eligible=False),entry(2,stage=1),entry(3,stage=4),entry(4,stage=0),entry(5,fought=False)]
        self.assertEqual(list(scope(states)),[("absent",0,False),("not_ready",0,False),("eligible",0,False),
                                            ("open",1,False),("continue",2,True),("continue",3,False)])

    def test_two_caps(self):
        samples=Counter(r[0]for r in scope([entry(i)for i in range(300)]))
        self.assertEqual(samples,dict(open=11,gap=10,budget=34,**{"continue":245}))
        windows=Counter(r[0]for r in scope([entry(i,eligible=not i%2)for i in range(200)]))
        self.assertEqual(windows,dict(open=64,not_ready=100,budget=36))

    def assess(self,raw,key=66):
        with tempfile.TemporaryDirectory()as td:
            file=Path(td)/"trace.bin";file.write_bytes(raw)
            return journal(file,[dict(t=0,key=2,room=1),dict(t=1,key=key,room=1)],[entry(0),None])

    def test_windows_certify_empty_plans_and_uncaptured_inputs(self):
        head,rows,ticks=self.assess(fake_data())
        self.assertEqual(ticks,[38,5])
        self.assertEqual(head["samples"],1)
        self.assertEqual(rows[0]["actor"],-75)
        self.assertTrue(all(v["chosen"]is None for v in rows[0]["results"].values()))
        with self.assertRaisesRegex(ValueError,"original final action"):self.assess(fake_data(),key=2)

    def test_bad_length_counts_and_time(self):
        for bad in (fake_data()[:-1],fake_data()+b"x",fake_data()[:-8]+struct.pack("<q",7)):
            with self.assertRaises(ValueError):self.assess(bad)


if __name__=="__main__":
    unittest.main()
