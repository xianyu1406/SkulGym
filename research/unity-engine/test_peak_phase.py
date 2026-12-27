import unittest,struct
import numpy as np
from peak_phase import parse,stat
class PhaseTest(unittest.TestCase):
    def make(self,ticks=2):
        z=[struct.pack('<q',1000)]
        for i in range(ticks):
            for k in range(5):
                bump=(i>0 and k>=2)*120
                current=100+(i>0 and k>=2)*20
                z.append(struct.pack('<iiqqq',i,k,200+i*100+k*5,current,100+bump))
        z.append(struct.pack('<qii',2,ticks,0));return bytearray(b''.join(z))
    def test_trace(self):
        t,x=parse(self.make(),2,1000)
        self.assertEqual(t,2)
        a=dict(tick=np.arange(2),room=np.array([1,1]),roomAfter=np.array([1,2]),map=np.array([1,0]))
        r=stat(x,(a,1000,1,{1:'one',0:''}),1000)
        self.assertEqual(r['increment']*2**20,120)
        self.assertEqual(r['absent']*2**20,100)
        self.assertEqual(r['parts']['plan']['new']*2**20,120)
        self.assertEqual(r['major'][0]['phase'],'plan')
        self.assertAlmostEqual(sum(z['wall']for z in r['parts'].values()),.12)
    def test_bad_streams(self):
        for change in [lambda s:s[:-1],lambda s:s+b'x',lambda s:s[32:]]:
            self.assertRaises(RuntimeError,parse,change(self.make()),2,1000)
        for pos,fmt,v in [(0,'q',10),(8,'i',5),(12,'i',3),(8+16,'q',999),
                          (8+32+8,'q',3),(-4,'i',1),(-8,'i',1),(-16,'q',-2)]:
            b=self.make();struct.pack_into('<'+fmt,b,pos,v)
            with self.assertRaises(RuntimeError):parse(b,2,1000)
if __name__=='__main__':unittest.main()
