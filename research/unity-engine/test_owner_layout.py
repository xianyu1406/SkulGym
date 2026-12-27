import struct
import unittest
from owner_layout import decompose,frame_set

class Layout(unittest.TestCase):
    def test_raw(self):
        def pack(after,k,x):
            return struct.pack('<10i4f',1,0,0,1,after,k,7,1,0,0,x,2.,0.,0.)
        buf=pack(0,2,1)+pack(1,2,2)+pack(0,3,1)+pack(0,2,8)+pack(0,0,1)
        self.assertEqual(frame_set(buf),{1:[(7,1.,2.),(7,1.,2.)]})
    def test_layout(self):
        x=[(1,3,0),(1,5,0),(2,7,0)]
        y=x[1::-1]+x[-1:]
        z=[(1,3,0),(1,7,0),(2,5,0)]
        a={t:x for t in range(5)}
        b={0:x,1:y,2:z,3:x+[x[0]],4:z}
        diff=decompose(a,b,4)
        self.assertEqual(diff['first'],dict(ordered=1,category=3,typed_position=2,position=3))
        self.assertTrue(diff['witness']['typed_same'])
        self.assertIsNone(decompose(a,b,3)['first']['position'])
        self.assertFalse(decompose({1:x},{1:z},2)['witness']['typed_same'])
        self.assertIsNone(decompose({1:x},{1:z},1)['first']['ordered'])
