from unittest import TestCase
from async_wait_review import decode,HEADER,ROW,pack
from async_wait_plan import arm

class NativePolls(TestCase):
    def example(self,items,enabled=True):
        return HEADER.pack(1,3,1000,enabled)+b''.join(ROW.pack(*v)for v in items)
    def test_read_only(self):
        rows=[(0,0,0,0,100,0),(1,-1,0,0,0,1),(1,0,1,0,110,0)]
        actions,delays=decode(self.example(rows,False),3,1000,3,False)
        self.assertEqual(delays[0]['seconds'],0.)
        self.assertEqual(pack(actions[0],1000)[0]['ms'],10.)
        self.assertEqual(delays[0]['sites'],[0])
    def test_multiple_sources_one_interval(self):
        data=self.example([(1,0,0,0,10,0),(1,2,0,0,10,0),(2,-1,0,1,13,5),(2,1,0,0,24,0)])
        reads,steps=decode(data,3,1000,3,True)
        self.assertEqual(len(steps),1)
        self.assertEqual(steps[0]['sites'],[0,2])
        self.assertEqual(steps[0]['seconds'],.013)
        self.assertFalse(pack(reads[1],1000)[0]['complete'])
    def test_missing_duplicate_or_wrong_claim(self):
        left=(0,0,0,0,10,0);right=(1,-1,0,1,15,1)
        for example in [[left],[right],[left,right,right],[left,(1,-1,0,1,15,2)],[left,(2,-1,0,1,0,1)]]:
            with self.assertRaises(RuntimeError):decode(self.example(example),3,1000,3,True)
        with self.assertRaises(RuntimeError):decode(self.example([left,right])[:-1],3,1000,3,True)
    def test_pacing_contrast(self):
        for a,b in [('map','required'),('load','load_required')]:
            x=arm(a);y=arm(b)
            self.assertEqual({k for k in x if x[k]!=y[k]},{'LAB_REQUEST_PACE'})
            self.assertEqual(x['LAB_REQUEST_PACE'],'record')
            self.assertEqual(y['LAB_REQUEST_PACE'],'pace')
