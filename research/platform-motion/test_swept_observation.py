import unittest
import math
from swept_observation import contact,distance,single,collect,summarize
from test_moving_exposure import actor,block


class BetweenReadings(unittest.TestCase):
    def test_disjoint(self):
        a=(0,0,1,1)
        self.assertIsNone(contact(a,a,(2,0,3,1),(4,0,5,1)))
        self.assertIsNone(contact(a,a,(-2,0,-1,1),(0,4,1,5)))
        self.assertAlmostEqual(distance(a,(2,2,4,5)),math.sqrt(2))

    def test_equal_touch(self):
        a=(0,0,1,1)
        self.assertEqual(contact(a,a,(1,0,2,1),(1,0,2,1)),(0.,1.))
        self.assertEqual(contact(a,a,(2,0,3,1),(1,0,2,1)),(1.,1.))
        self.assertEqual(contact(a,a,(-3,0,-2,1),(3,0,4,1)),(1/3,2/3))

    def test_off_between(self):
        a=(0,0,1,1);q=single(a,a,block(-1,1,4),block(3,0))
        self.assertTrue(q["ending"]and q["predicted"]and q["swept"])
        self.assertFalse(q["initial_touch"]or q["last_touch"]or q["both"] or q["teleport"])

    def test_no_observation(self):
        x=actor(3);y=actor(4);x["box"]=[block(-1,1)];y["source"]=10
        q=collect("sample",[x,y],[dict(t=4,readable=True,owner=9)])
        score=summarize([q]);self.assertEqual(score["n"],1)
        self.assertEqual(score["visibility"],{"source_gap":1})
        self.assertFalse(score["series"]["all"]["rows"])

    def test_discontinuous(self):
        x=actor(3);y=actor(4)
        x["box"]=[block(-3,1,6)]
        y["box"]=[block(3,0)]
        z=collect("sample",[x,y],[dict(t=4,readable=True,owner=9)])
        s=summarize([z])
        self.assertEqual(s["series"]["all"]["channels"]["left"]["match"],1)
        self.assertEqual(s["series"]["stable"]["rows"],{})

    def test_invalid_geometry(self):
        a=(0,0,1,1)
        with self.assertRaises(ValueError):contact(a,a,(4,2,1,3),a)
        with self.assertRaises(ValueError):contact(a,a,(1,0,2,float("nan")),a)


if __name__=="__main__":unittest.main()
