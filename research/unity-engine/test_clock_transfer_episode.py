import unittest
from clock_transfer_episode import screen
class Progress(unittest.TestCase):
    @staticmethod
    def sample(m):
        return {k:[dict(crossing=v)for v in series]for k,series in
             [('reference',[30,34]),('both',[70,86]),('map',m)]}
    def test_pairs(self):
        v=screen(self.sample([32,34]))
        self.assertEqual((v['center'],v['improved']),(32,True))
        self.assertFalse(screen(self.sample([70,33]))['improved'])
    def test_missing(self):
        result=screen(self.sample([None,31]))
        self.assertFalse(result['valid']or result['improved'])
