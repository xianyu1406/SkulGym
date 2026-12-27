from native_unload import parse
import unittest
class Native(unittest.TestCase):
    def setUp(self):
        self.a='Unloading 0 unused Assets to reduce memory usage. Loaded Objects now: 110.'
        self.b='Total: 6.5 ms (FindLiveObjects: 1.0 ms CreateObjectMapping: 0.5 ms MarkObjects: 5.0 ms DeleteObjects: 0.0 ms)'
    def test_ok(self):
        x,e=parse([self.a,'note',self.b])
        self.assertEqual(e,[])
        self.assertEqual([x[0][k]for k in ('loaded','unloaded','mark','total')],[110,0,5.,6.5])
    def test_errors(self):
        x,e=parse([self.b,self.a,self.a,self.b.replace('6.5','7.5'),self.a])
        self.assertEqual(len(x),1)
        self.assertEqual([v[1]for v in e],['time only','no timing','unclosed time','no timing'])
