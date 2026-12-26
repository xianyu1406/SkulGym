import unittest
from movement_windows import Point,detect,verify,primitives,classify
class MotionEvidence(unittest.TestCase):
    def test_positions_without_input(self):
        pts=[Point(t,(0,0),(),True)for t in range(0,421,60)]
        self.assertFalse(detect(pts,[0]*421,180)['candidates'])
        z=detect(pts,[1,2]*211,180)
        self.assertEqual(z['summary']['spans'],1)
        self.assertEqual(z['summary']['controls'],420)
        self.assertEqual(z['summary']['reversals'],419)
        self.assertEqual(z['candidates'][0]['classes'],['confined'])
    def test_progress_and_unknown_break_windows(self):
        pts=[Point(t,(0,0),(t//120,),True)for t in range(0,421,60)]
        self.assertFalse(detect(pts,[1]*421,180)['candidates'])
        pts=[Point(t,(1,0),(),t!=120)for t in range(0,241,60)]
        self.assertFalse(detect(pts,[1]*241,180)['candidates'])
        pts=[Point(t,(1,0),(),True)for t in (0,60,121,181)]
        self.assertFalse(detect(pts,[1]*182,180)['candidates'])
    def test_oscillation_and_travel(self):
        self.assertEqual(classify(240,150,6,1,4,10),('return',))
        self.assertEqual(classify(240,150,6,7,10,12),())
        self.assertEqual(classify(240,59,6,0,.4,10),())
        self.assertEqual(classify(240,60,6,0,.4,10),('confined','return'))
        self.assertEqual(primitives(0,6,[1,0,2,0,1,1])['flips'],2)
        with self.assertRaises(ValueError):classify(240,170,2,7,3,10)
if __name__=='__main__':unittest.main()
