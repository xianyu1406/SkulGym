import unittest,contextlib,io,json
from pathlib import Path
from time_bands import verify,balanced
from native_capacity_export import verify as cohorts
from pure_result import audit as account

class PortableResults(unittest.TestCase):
    def setUp(self):
        self.root=Path(__file__).parent/'matched-results'
    def test_work(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(account(self.root/'no-planner26.json'),144000)
            broad=cohorts(self.root/'native-width-eight26.json')
            paired=cohorts(self.root/'native-width-top26.json')
        self.assertEqual(set(broad['stats']),set('12345678'))
        self.assertEqual(sum(q['clients'] for q in broad['stats'].values()),99)
        self.assertLessEqual({r['trial']for r in paired['batches']},{r['trial']for r in broad['batches']})
        self.assertEqual([x['width']for x in paired['batches']],[6,8,7,7,8,6])
    def test_balanced(self):
        with contextlib.redirect_stdout(io.StringIO()):
            a=verify(str(self.root/'image-intervals26.json'))
        self.assertEqual(sum(q['expected']['faster']for q in a['pairs']),217)
        self.assertEqual(sum(q['expected']['n']for q in a['pairs']),36000)
    def test_small(self):
        rows=[[0,0,1,8,4],[1,1,1,4,8]]
        self.assertEqual(balanced(rows,1)['rate_ratio'],2)
        for b in [[1,0,1,4,8],[2,1,1,4,8],[1,1,2,4,8],[1,1,1,float('nan'),8]]:
            with self.assertRaises(ValueError):balanced([rows[0],b],1)

if __name__=='__main__':unittest.main()
