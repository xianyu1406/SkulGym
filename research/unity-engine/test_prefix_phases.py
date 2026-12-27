import unittest
from prefix_phases import first_change
class Events(unittest.TestCase):
    def setUp(self):self.hit=('contact','target',0,5.,0,0,('state',))
    def test_disjoint_is_only_timing(self):
        v=first_change({2:[self.hit]},{3:[self.hit]})
        self.assertEqual(v['first']['timing'],2)
        self.assertEqual(v['counts']['timing'],2)
        for k in ('value','order','within_type_receiver','event_state'):
            self.assertIsNone(v['first'][k])
    def test_value(self):
        v=first_change({4:[self.hit]},{4:[self.hit[:3]+(7.,)+self.hit[4:]]})
        self.assertEqual(v['first']['value'],4)
        self.assertIsNone(v['first']['order'])
    def test_who(self):
        r=self.hit[:2]+(1,)+self.hit[3:]
        v=first_change({1:[self.hit]},{1:[r]})
        self.assertEqual(v['first']['within_type_receiver'],1)
        self.assertIsNone(v['first']['timing'])
        self.assertIsNone(v['first']['value'])
    def test_order(self):
        d=self.hit[:1]+('new',)+self.hit[2:]
        x=first_change({0:[d,self.hit]},{0:[self.hit,d]})
        self.assertEqual(x['first']['order'],0)
        self.assertIsNone(x['first']['within_type_receiver'])
if __name__=='__main__':unittest.main()
