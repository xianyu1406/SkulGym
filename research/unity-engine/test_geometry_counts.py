import numpy as np
import unittest
from null_draw_review import counts

class Coverage(unittest.TestCase):
    def test_accounted(self):
        m=np.array([[0,7,4,4,1,2,1],[1,3,2,2,1,0,1]])
        q=counts(m,'geometry')
        self.assertEqual(q['eligible_ticks'],2)
        self.assertEqual(q['skipped'],6)
        with self.assertRaises(RuntimeError):counts(m,'measure')
        m[:,3]=0
        self.assertEqual(counts(m,'measure')['skipped'],0)
        with self.assertRaises(RuntimeError):counts(m,'geometry')
        with self.assertRaises(RuntimeError):counts(m,'original')
    def test_invalid(self):
        for bad in [[0,1,2,2,0,0,0],[0,1,1,2,0,0,0],[1,4,1,1,1,2,0]]:
            with self.assertRaises(RuntimeError):counts(np.array([bad]),'geometry')

if __name__=='__main__':unittest.main()
