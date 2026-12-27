import unittest
import numpy as np
from phase_components import check_readback,settings,contrasts,early
class Axes(unittest.TestCase):
    def test_scope(self):
        raw=[(4,j,.001)for j in range(8)]
        logical=float(np.float32(1/60))
        for arm,ids in [('original',[]),('reference',[]),('both',[0,1,2,3]),('camera',[2,3]),('logical',[0,1])]:
            done=[(f,z,logical if z in ids else v)for f,z,v in raw]
            self.assertEqual(check_readback(raw,done,4,1,arm),len(ids))
            if ids:
                with self.assertRaises(Exception):check_readback(raw,done,5,1,arm)
        with self.assertRaises(Exception):check_readback(raw,raw[:-1],4,1,'both')
    def test_effects(self):
        variables=('first','fade_out','fade_in','after_fade','camera','crossing','wall','paused','fixed','seconds')
        lift={'original':10,'logical':8,'camera':7,'both':4}
        trial=[dict(arm=key,**dict.fromkeys(variables,lift[key]))for key in settings(False)]
        z=contrasts(trial)
        self.assertEqual(z['camera']['effects']['interaction'],-1)
        self.assertEqual(z['first']['effects']['camera_main'],-3.5)
        trial[-1]['wall']=None
        self.assertIsNone(contrasts(trial)['wall']['effects'])
    def test_independent_support(self):
        def make(t):return [dict(arm=role,data=dict(used=dict(spans=[dict(kind=1,first=y)])))for role,y in zip(settings(True),t)]
        self.assertTrue(early(make([1,52,53,2])))
        self.assertFalse(early(make([1,32,43,2])))

    def test_method_coverage(self):
        from phase_components import CLOCK_SITES
        self.assertEqual(CLOCK_SITES,(1,1,2,1,1,1,1,1))
        self.assertEqual(sum(CLOCK_SITES),9)
