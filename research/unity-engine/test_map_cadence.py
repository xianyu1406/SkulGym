import struct
import unittest
import numpy as np
from map_cadence import segments,admissible,check_receipts

class Pace(unittest.TestCase):
    def test_covered(self):
        self.assertEqual(segments([0,1,0,1,1]),[[1,2],[3,5]])
        m=dict(tick=np.arange(4),unity=np.arange(4)+6)
        v=b''.join(struct.pack('<3i2q',k,6+k,f,x,y)for k,(f,x,y) in enumerate([(0,0,0),(15,5,20),(3,23,23),(4|8,43,43)]))
        sig=b''.join(struct.pack('<4iq',k+6,k,0,0,t)for k,t in enumerate([0,20,23,43]))
        s=check_receipts(v,sig,m,1000,'map')
        self.assertEqual((s['paid'],s['already_late'],s['outside']),(1,1,0))
        with self.assertRaises(Exception):check_receipts(v,sig,m,1000,'both')
    def test_unwarranted(self):
        a=dict(technical=True,program='code',code={},extend=True,summary=dict(observations=[
          dict(arm='reference',after_fade=w) for w in (35,36)]))
        b=dict(technical=True,program='code',code={},summary=dict(complete=True,observations=[
          dict(arm='both',camera=60,fade_out=30,fade_in=30,after_fade=w)for w in (61,90)]))
        admissible(a,b)
        b['summary']['observations'][1]['after_fade']=60
        with self.assertRaises(Exception):admissible(a,b)
