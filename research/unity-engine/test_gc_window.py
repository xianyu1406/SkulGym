import unittest
from gc_window import summarize,pair,mask
class Collection(unittest.TestCase):
    def row(self,id_,group,cpu=4,events=(),sample=None):
        return dict(work='id',case='A',cpu=[cpu],indices=list(events),count=len(events),id=id_,batch=group,
              interval=sample or [1,1,1,1,1])
    def test_references(self):
        rows=[self.row('obs','batch1',events=[2],sample=[4,4,13,4,4]), self.row('same','batch1'),
              self.row('other','batch2',sample=[1,1,4,1,1]),self.row('other2','batch2',sample=[1,1,6,1,1]),
              self.row('unrelated','batch3',cpu=3)]
        rec=pair(rows);w=rec[0]['windows']
        self.assertEqual((len(w),w[1]['median'],w[1]['other_batches']),(3,5,1))
        s=summarize(rec)['A']['windows']['core']
        self.assertEqual((s['matched'],s['tail_intersection']),(1,1))
        self.assertAlmostEqual(s['signed_s'],.000008)
    def test_missing(self):
        data=pair([self.row('a','first',events=[1]),self.row('b','second',events=[2])])
        v=summarize(data)['A']['windows']['core']
        self.assertEqual((v['matched'],v['unknown']),(0,2))
        self.assertIsNone(v['median_signed_us'])
    def test_overlapping(self):
        self.assertEqual(mask(8,[0,1,6],1),[0,1,2,5,6,7])
        x=pair([self.row('a','first',events=[0,1])])
        self.assertEqual(len(x[0]['windows']),3)
        x[0]['windows'].pop()
        with self.assertRaises(ValueError):summarize(x)
    def test_no_signal(self):
        z=summarize(pair([self.row('a','one')]))['A']
        self.assertEqual(z['increments'],0);self.assertEqual(z['windows']['core']['scope'],0)
if __name__=='__main__':unittest.main()
