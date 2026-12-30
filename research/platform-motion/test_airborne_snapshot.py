import io
import struct
import unittest

from airborne_snapshot import STEP, trajectory, assess, metric


def record(states):
    return io.BytesIO(struct.pack("<i",len(states))+b"".join(STEP.pack(*z)for z in states))


def observed():
    return dict(length=3,buttons=[2,2,1],x=[1.,2.,1.],y=[2.,1.,0.],landing=7)


class Tests(unittest.TestCase):
    def test_absent_hazards_are_not_negative(self):
        z=trajectory(record([(1,2,0,-1,1.,2.,.05)]),False)
        self.assertIsNone(assess(z,dict(known=False,target=7,goal=7,source=3),observed())["exposure"])
        with self.assertRaises(ValueError):
            trajectory(record([(1,2,8,-1,1.,2.,.05)]),False)
        with self.assertRaises(ValueError):
            trajectory(record([(1,2,0,-1,1.,2.,.05)]),True)

    def test_first_support_and_measure(self):
        z=trajectory(record([(1,2,8,-1,1.,2.,0.),(2,2,8,-1,2.,1.,0.),(3,1,24,7,1.,0.,0.)]),True)
        x=assess(z,dict(known=True,target=7,goal=10,source=3),observed())
        self.assertTrue(x["landed"]and x["edge"]and x["correct"]and x["within"])
        self.assertEqual(x["same"],3)
        self.assertEqual(x["residuals"]["3"]["distance"],0.)
        self.assertEqual(x["exposure"],1)
        self.assertIsNone(x["first_error"])

    def test_no_credit_after_first_command_change(self):
        track=trajectory(record([(1,0,8,-1,1.,1.,0.),(2,2,8,4,2.,1.,0.)]),True)
        x=assess(track,dict(known=True,target=7,goal=10,source=3),observed())
        self.assertEqual(x["same"],0)
        self.assertFalse(x["residuals"]["1"]["matched"]or x["correct"])
        self.assertEqual(x["first_error"],1)
        self.assertIsNone(metric([])["later"]["errors"]["1"]["median"])

    def test_no_reuse_after_landing(self):
        with self.assertRaises(ValueError):
            trajectory(record([(1,2,8,3,1.,2.,1.),(2,2,8,-1,2.,3.,1.)]),True)
        with self.assertRaises(ValueError):
            trajectory(record([(1,2,24,-1,1.,2.,0.),(2,3,8,4,2.,3.,1.)]),True)
        with self.assertRaises(ValueError):
            trajectory(record([]),True)

    def test_finite_channel(self):
        with self.assertRaises(ValueError):
            trajectory(record([(1,2,8,-1,float("nan"),1.,2.)]),True)
        with self.assertRaises(ValueError):
            trajectory(record([(1,2,16,-1,1.,1.,2.)]),False)


if __name__=="__main__":
    unittest.main()
