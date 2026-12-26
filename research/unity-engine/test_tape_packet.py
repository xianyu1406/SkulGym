from tape_packet import pack,unpack,account
import json,struct,unittest
class Packet(unittest.TestCase):
    def test_every_bit(self):
        keys=[0,*[2**i for i in range(18)],17,18,20,257]
        data=pack(keys,700)
        self.assertEqual(keys,unpack(data,700))
        with self.assertRaises(ValueError):unpack(data,701)
        with self.assertRaises(ValueError):unpack(dict(data,samples='5*76'*len(keys)),700)
    def test_bounds(self):
        d=pack([2**17]*960,0)
        self.assertLess(len(json.dumps(dict(d,token='a'*64,id=999999,op='auto'),separators=(',',':'))),4096)
        for seq in ([],[3],[12],[1<<18],[-1],[1.0],[True],[0]*961):
            with self.assertRaises(ValueError):pack(seq,0)
        with self.assertRaises(ValueError):pack([0],1200000)
    def test_early_end(self):
        fmt=lambda a,b,c:struct.pack('<iii',a,b,c)
        a=fmt(0,10,4)+fmt(10,5,5)
        self.assertEqual(account(a+fmt(13,2,-1),13)['unused'],2)
        self.assertTrue(account(a+fmt(15,0,-1),15)['complete'])
        for z in (fmt(16,-1,-1),fmt(10,5,-1),fmt(15,1,-1),fmt(13,2,0)):
            with self.assertRaises(ValueError):account(a+z,struct.unpack('<iii',z)[0])
if __name__=='__main__':unittest.main()
