import unittest
import numpy as np
from press_witness import compare,synthetic
from precision_review import timestamp_variants

class PressTimes(unittest.TestCase):
    def test_discriminates_a_power_boundary(self):
        start=3.803124189376831
        index=np.array([61189,61219])
        z=timestamp_variants(index,start)
        self.assertEqual(z['step_first'][1]-z['step_first'][0],.5)
        self.assertEqual(z['round_end'][1]-z['round_end'][0],.49993896484375)
        total,bad,examples=compare(index,z['round_end'],np.array([False,True]),start)
        self.assertEqual(total['native_flag_error'],0)
        self.assertEqual(total['discriminating'],len(examples))
        self.assertEqual(bad['step_first_flag'],1)
        self.assertEqual(bad['round_end_timestamp'],0)
    def test_first_and_unrelated_bad_flag(self):
        ix=np.array([1,30,61])
        times=timestamp_variants(ix,5.)['step_first']
        total,_,_=compare(ix,times,np.array([True,True,True]),5.)
        self.assertEqual(total['paired'],2)
        self.assertEqual(total['off_boundary'],1)
        self.assertEqual(total['native_flag_error'],1)
    def test_script_has_no_opposites(self):
        for p in range(30):
            v=synthetic(300,p)
            self.assertEqual(set(v),{0,1,2,4,8})
            for k in range(4):
                x=np.flatnonzero(v&(1<<k))
                self.assertEqual(len(x),10)
                self.assertTrue(np.all(np.diff(x)==30))

if __name__=='__main__':unittest.main()
