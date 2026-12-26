from contact_signal import parse,audit,cleaned,summarize
import unittest

class ContactSignals(unittest.TestCase):
    def test_aggregate_and_unknown(self):
        self.assertEqual(parse(['A|-14|||Basic|0.00|False','A|-14|||Basic|5|True']),{-14:5})
        self.assertEqual(parse([]),{})
        for k in ['A|n|||Basic|0|False','other||||Basic|8|True','A|14|||Basic|nan|False','A|1|0']:
            self.assertIsNone(parse([k]))
    def test_no_cross_boundary(self):
        groups=[dict(events=[[1,0,4,5,0]],limit=15),dict(events=[[16,0,4,5,4]],limit=150)]
        q=summarize(groups)['90']
        self.assertEqual(q['zero']['censored'],1)
        self.assertEqual(q['source']['none']['amount'],4)
        self.assertEqual(q['paid']['none'],1)
    def test_source_and_location_separate(self):
        q=cleaned(audit([[1,1,4,2,0],[62,1,8,2,10],[123,1,8,2,10]],220,90))
        self.assertEqual(q['zero']['event'],1)
        self.assertEqual(q['zero']['local'],0)
        self.assertEqual(q['source']['zero']['hits'],1)
        self.assertEqual(q['local']['paid']['hits'],1)
        self.assertEqual(q['damage'],20)
    def test_too_late_and_censored(self):
        ev=[[1,1,4,2,0],[3,1,4,2,6],[50,1,4,2,0],[87,1,4,2,12],[89,2,4,2,0]]
        x=cleaned(audit(ev,101,90))
        self.assertEqual(x['local']['both']['amount'],12)
        self.assertEqual(x['local']['none']['amount'],6)
        self.assertEqual(x['zero']['known'],1)
        self.assertEqual(x['zero']['censored'],1)
        with self.assertRaises(ValueError):audit([ev[0],ev[0]],10,45)
if __name__=='__main__':unittest.main()
