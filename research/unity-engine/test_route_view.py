import unittest
from route_view import compute,render

def dataset():
    return dict(schema=1,proof='0'*64,rows=[
       dict(code=t+i,summary=dict(approach=3,focus=1,air=1,first_next=None,advanced=False,status='stalled'),
           points=[[j,0.,0.,1,k,2]for j,k in enumerate((1,2,1))],first=0,end=4,passage=None,
           asks=2,flips=[1,2],hits=1) for t in 'ABCD'for i in 'ab'])
class Comparison(unittest.TestCase):
    def test_count(self):
        d=dataset();rows=compute(d)
        self.assertEqual(len(rows),8)
        self.assertTrue(all(t['focus']==1 and t['backtracks']==1 for t in rows))
        self.assertNotIn('__EVENTS__',render(d,rows))
    def test_inconsistent(self):
        d=dataset();d['rows'][3]['points'][1][0]=0
        with self.assertRaises(ValueError):compute(d)
        with self.assertRaises(ValueError):compute(dict(dataset(),rows=[]))
