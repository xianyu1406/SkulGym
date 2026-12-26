import unittest
from title_costs import span
class BootOverlap(unittest.TestCase):
    def one(self,n,start,end):
        return dict(order=n+1,earlier=n,enter=start,done=end,completed=True)
    def test_triple(self):
        q=span([self.one(0,0,6),self.one(1,2,8),self.one(2,4,10)],3)
        self.assertEqual(q['occupancy'],[0,4,4,2])
        self.assertEqual(q['overlap_once'],6)
        self.assertEqual(q['span'],10);self.assertEqual(q['busy_seconds'],18)
        with self.assertRaises(ValueError):span([self.one(0,0,6),self.one(1,2,8),self.one(2,4,10)],2)
    def test_sequential(self):
        q=span([self.one(0,0,6),self.one(1,6,7),self.one(2,8,10)],1)
        self.assertEqual(q['idle'],1)
        self.assertEqual(q['overlap_once'],0)
        self.assertEqual(q['busy_seconds'],9)
    def test_stop(self):
        with self.assertRaises(ValueError):span([dict(self.one(0,0,8),completed=False)],2)
        with self.assertRaises(ValueError):span([self.one(0,1,0)],2)
if __name__=='__main__':unittest.main()
