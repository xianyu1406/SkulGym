import unittest
from cohort_contract import Segment,combine,ratio
class RateTests(unittest.TestCase):
    def test_overlap(self):
        x=combine([Segment(1,0,10,900,180,'budget'),Segment(2,1,5,200,100,'death')],
            inclusive=15,dispatch=20,expected_width=2)
        self.assertEqual(x['occupancy'],[0,6,4])
        self.assertEqual(x['overlap'],.4)
        self.assertEqual(x['control_hz'],110)
        self.assertEqual(x['dispatch_combat'],14)
    def test_reset(self):
        x=combine([Segment(1,3,5,2,1,'budget'),Segment(1,0,2,2,0,'budget')],inclusive=6,dispatch=6,expected_width=1)
        self.assertEqual(x['occupancy'],[1,4])
        self.assertAlmostEqual(x['control_hz'],.8)
    def test_invalid(self):
        a=Segment(1,0,1,5,4,'budget')
        for b in [a,Segment(1,1,3,4,4,'budget'),Segment(1,1,2,1,2,'budget'),Segment(1,1,2,3,0,''),Segment(1,1,2,0,0,'death')]:
            with self.assertRaises(ValueError):combine([a,b],inclusive=2,dispatch=3,expected_width=1)
        with self.assertRaises(ValueError):combine([a],inclusive=1,dispatch=1,expected_width=2)
        with self.assertRaises(ValueError):combine([a],inclusive=3,dispatch=2,expected_width=1)
    def test_averages(self):
        self.assertIsNone(ratio([{'r':1}],[{'r':0}],'r'))
        self.assertAlmostEqual(ratio([{'r':4},{'r':25}],[{'r':2},{'r':8}],'r'),2.5)
        self.assertEqual(ratio([{'r':0}],[{'r':2}],'r'),0.)

if __name__=='__main__':unittest.main()
