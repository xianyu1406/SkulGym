import unittest
from owner_compare import organize,compare
class ActorPair(unittest.TestCase):
    def view(self,ident=30,key=2,dx=0.,dt=0.,missing=False,incomplete=False):
        records=[]
        for i in range(4):
            for edge in range(2):
                records.append((i,0,1,3,edge,0 if missing else ident,key,'motion',0,0,
                   1.+(dx if i>=1 else 0),0.,float(i)+(dt if i>=2 else 0),0.))
        return organize(records[:-1]if incomplete else records,4,[2]*4)
    def test_identity(self):
        a=compare(self.view(200),self.view(-144),4)
        self.assertEqual(a['matched_rows'],8)
        self.assertTrue(all(v is None for v in a['first'].values()))
    def test_precision(self):
        a=compare(self.view(),self.view(dx=.0001,dt=.001),4)
        self.assertEqual(a['first']['position'],1)
        self.assertIsNone(a['first']['position_large'])
        self.assertEqual(a['first']['time_large'],2)
        b=compare(self.view(),self.view(dx=.002,dt=.00001),4)
        self.assertEqual(b['first']['position_large'],1)
        self.assertIsNone(b['first']['time_large'])
    def test_missing(self):
        missing=self.view(missing=True)
        self.assertEqual(compare(missing,missing,4)['missing_rows'],8)
        self.assertEqual(compare(self.view(),missing,4)['unmatched_ticks'],4)
        self.assertEqual(compare(self.view(),self.view(key=3),2)['matched_rows'],0)
        with self.assertRaises(ValueError):self.view(incomplete=True)
if __name__=='__main__':unittest.main()
