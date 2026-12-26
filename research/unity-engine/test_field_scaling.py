import unittest
from field_scaling import summarize,check
from pathlib import Path
import contextlib,io

class Exposure(unittest.TestCase):
    def setUp(self):
        self.a=dict(case='cold',setting='current',placement='os',version='test',budget=1000,
            width=1,inputs=1000,usable=600,dispatch=18,inclusive=16,active=10,overlap=1,
            ends={'budget':1},single_high=800,peak=799,cpu=9,cpu_wall=10,p95=100,p99=350,
            startup=2,reset=1,warnings=0,page_growth=0,sys_low=14000,commit_low=8000,free_low=10900,vram_low=5000,
            repeat=3,double=0)
    def test_wall_time(self):
        a=self.a
        rows=summarize([a,dict(a,inputs=600,usable=250,active=8,ends={'death':1}),
                        dict(a,width=2,peak=1550,overlap=.7,inputs=1920,ends={'death':1,'budget':1})])
        x,y=rows.values()
        self.assertAlmostEqual(x['active_hz'],1600/18)
        self.assertAlmostEqual(x['inclusive_hz'],1600/32)
        self.assertAlmostEqual(y['overlap'],.7)
        self.assertAlmostEqual(y['combat_inclusive_relative'],(600/16)/(850/32))
        self.assertEqual(x['ends'],dict(budget=1,death=1))
        self.assertEqual(x['changed_repeat'],6)
    def test_no_extrapolation(self):
        for param in [dict(peak=820),dict(usable=1001),dict(dispatch=12),dict(overlap=6),
          dict(page_growth=10),dict(warnings=1),dict(free_low=5120),dict(ends={}),dict(inputs=6000)]:
            with self.assertRaises(ValueError):summarize([dict(self.a,**param)])
    def test_export(self):
        for f in sorted((Path(__file__).parent/'field-results').glob('*.json')):
            with contextlib.redirect_stdout(io.StringIO()):
                packet=check(f)
            self.assertTrue(packet['cases'])
            self.assertFalse(any('seed'in row for row in packet['cases']))

if __name__=='__main__':unittest.main()
