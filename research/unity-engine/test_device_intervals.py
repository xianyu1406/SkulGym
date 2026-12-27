import unittest
from device_intervals import profile
class Marker(unittest.TestCase):
    def setUp(self):
        self.a=dict(tick=0,room=1,wall=20,clock=10.0,frequency=1000,clips=4,loaded=2,unloaded=2,
               loading=0,missing=0,other=0,failed=0,unknown=4,reported=0,active=1,playing=0,sources=2,scan=1)
        self.b=self.a|dict(tick=120,wall=220,clock=10.2)
    def test_time(self):
        q=profile([self.a,self.b]);self.assertTrue(q['monotone'])
        self.assertAlmostEqual(q['ratios']['wall'],1)
        self.assertAlmostEqual(q['ratios']['nominal'],.1)
        self.assertEqual(q['peak_unknown'],4)
        self.assertEqual(q['peak_reported'],0)
        self.assertEqual(profile([self.a])['ratios']['wall'],None)
    def test_still(self):
        q=profile([self.a,self.b|dict(clock=10)])
        self.assertEqual(q['ratios']['wall'],0)
        q=profile([self.a,self.b|dict(clock=0)])
        self.assertFalse(q['monotone']);self.assertIsNone(q['ratios']['wall'])
    def test_fail(self):
        for d in (dict(tick=0),dict(wall=20),dict(frequency=8000),dict(clock=float('nan')),dict(loaded=9),
                  dict(playing=3),dict(unknown=0),dict(reported=8)):
            with self.assertRaises(ValueError):profile([self.a,self.b|d])
if __name__=='__main__':unittest.main()
