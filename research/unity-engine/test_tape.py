import unittest
import numpy as np
from time_tape import encode,decode
from pathlib import Path

class RecordedTime(unittest.TestCase):
    def test_two_channels(self):
        x=np.full(310,1/60,dtype='<f4');y=x.copy();y[11]=.009
        a=decode(encode(x,y));self.assertTrue(np.array_equal(x,a[:,0])and np.array_equal(y,a[:,1]))
    def test_no_missing_or_invalid_steps(self):
        a=np.full(280,.02,dtype='<f4')
        with self.assertRaises(ValueError):decode(encode(a,a)[:-1])
        with self.assertRaises(ValueError):encode(a,a[:-1])
        for v in [0,-1,.26,np.nan,np.inf]:
            b=a.copy();b[45]=v
            with self.assertRaises(ValueError):encode(b,a)
    def test_nonclock_injection_absent(self):
        src=Path(__file__).parent/'support'/'TimeTape.cs.in'
        code=src.read_text(encoding='utf8')
        for forbidden in ('Time.fixedDeltaTime=','Time.timeScale=','Physics2D.Simulate','Random.InitState','Random.state='):
            self.assertNotIn(forbidden,code)
