from incremental_cost import incremental
from unittest import TestCase

class NewWork(TestCase):
    def test_no_double_count(self):
        prior=dict(safety='a',resource_digest='b',admissions=1,frames=4,status='completed',closed=1)
        other=dict(prior,frames=8)
        self.assertEqual(incremental({'a':prior},{'a':prior,'b':other}),[other])
        with self.assertRaises(RuntimeError):incremental({'a':prior},{'a':other})
        with self.assertRaises(RuntimeError):incremental({'a':prior},{'b':prior})
