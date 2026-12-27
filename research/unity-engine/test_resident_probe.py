from resident_probe import parse,calculate
import struct
import unittest

class Resident(unittest.TestCase):
    def fixture(self):
        def block(i,r,peak):
            return struct.pack('<4i11q',i,5+i,r,1,404,102,530,660,130,105,peak,243,260,800*i,800*i+16)
        data=struct.pack('<q',1000)+block(0,0,107)+block(3,1,220)+block(5,1,220)+struct.pack('<i',3)
        stream=dict(tick=list(range(5)),room=[0,0,0,1,1],unity=list(range(5,10)),unityAfter=list(range(6,11)))
        return data,stream
    def test_boundaries(self):
        raw,m=self.fixture();v=parse(raw,m,1000)
        q=calculate(v,1000,dict(private=220/2**20,working=260/2**20))
        self.assertEqual(q['high']['tick'],3)
        self.assertEqual(q['external_minus_internal']['private'],0)
        self.assertEqual(q['largest'][0]['room'],1)
        self.assertEqual(q['timestamp_us']['total'],48000.)
    def test_gaps(self):
        raw,m=self.fixture()
        with self.assertRaises(Exception):parse(raw[:-4],m,1000)
        with self.assertRaises(Exception):parse(raw,m,100)
        with self.assertRaises(Exception):parse(raw,dict(m,room=[0]*5),1000)
