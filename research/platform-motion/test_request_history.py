import unittest

from request_history import summarize


def measure(codes):
    return summarize([dict(requested=str(int(c is not None)), to=str(c)) for c in codes], 7)


class TestHistory(unittest.TestCase):
    def test_one_long_diversion(self):
        got = measure([7] * 89 + [12] * 11)
        self.assertEqual(got["direct_changes"], [[89, 7, 12]])
        self.assertEqual(got["other"], 11)
        self.assertEqual(got["longest_other_run"], 11)
        self.assertIsNone(got["first_back"])

    def test_different_after_unknown(self):
        got = measure([7, None, 12, -1, 7, 7, 19, 16, 7])
        self.assertEqual(got["different_after_gap"], [[2, 7, 12], [4, 12, 7]])
        self.assertEqual(got["direct_changes"], [[6, 7, 19], [7, 19, 16], [8, 16, 7]])
        self.assertEqual([got[k] for k in ("idle", "unbound", "other", "original")], [1, 1, 3, 4])
        self.assertEqual(got["first_back"], 4)

    def test_return_without_new_target(self):
        got = measure([7, None, None, 7, -1, 7])
        self.assertEqual(got["direct_changes"] + got["different_after_gap"], [])
        self.assertIsNone(got["first_away"])

    def test_empty_and_corrupt(self):
        self.assertEqual(measure([])["steps"], 0)
        for codes in ([None], [1], [-1]):
            with self.assertRaises(ValueError):
                measure(codes)
        with self.assertRaises(ValueError):
            summarize([dict(requested="?", to="7")], 7)

    def test_end_exclusive(self):
        got = measure([7, 9, 9, 7])
        self.assertEqual([ [v["start"], v["end"]] for v in got["spans"] ], [[0,1],[1,3],[3,4]])
