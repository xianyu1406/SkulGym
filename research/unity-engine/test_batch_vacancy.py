import itertools
import unittest
from batch_vacancy import exact_minimum,fifo,occupation

class Runtime(unittest.TestCase):
    def test_oracle(self):
        for w in (1,2,3):
            for jobs in ([8,6,5,3,2],[3,3,2,2,2],[3,1,6,8,4,9],[10,1,2,5,6,6]):
                brute=min(max(sum(j for j,n in zip(jobs,a)if n==i)for i in range(w))
                          for a in itertools.product(range(w),repeat=len(jobs)))
                self.assertEqual(exact_minimum(jobs,w),brute)
                self.assertGreaterEqual(fifo(jobs,w),brute)
    def test_overlap(self):
        self.assertEqual(occupation([dict(start=0,end=2,elapsed=2),dict(start=1,end=4,elapsed=3)],2),[0.,3.,1.])
        with self.assertRaises(ValueError):exact_minimum([1.]*13,3)
