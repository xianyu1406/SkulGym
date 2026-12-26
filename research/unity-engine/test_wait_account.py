import unittest
import numpy as np
from wait_account import map_transition,combine

class Waiting(unittest.TestCase):
    def test_transition_not_same_as_pause(self):
        flags=np.array([0,2,7,7,3,0,1,3,5,5,0],dtype=int)
        self.assertEqual(np.flatnonzero(map_transition(flags)).tolist(),[1,3,7,9])
    def test_parallel_time_is_additive_only_as_client_time(self):
        v=dict(active_s=10.,pace_s=3.,request_s=1.,map_s=2.,map_only_s=.5,common_s=1.5,frames=24000,collections=4,changes=1,crossings=2,
            logic_s=95.,request_checks=112,unavailable_ticks=10,heap=dict(high=dict(monoHeap=106,reserved=205,allocated=167)),peak=901,
            event=dict(gc=dict(n=4,elapsed=.41,agent=.11)))
        merged=combine([v,dict(v,active_s=20.,peak=912)])
        self.assertEqual(merged['frames'],48000)
        self.assertEqual(merged['active_s'],30.)
        self.assertEqual(merged['max_private'],912)
        self.assertAlmostEqual(merged['pace_fraction'],.2)
        self.assertAlmostEqual(merged['event']['gc']['elapsed'],.82)

if __name__=='__main__':unittest.main()
