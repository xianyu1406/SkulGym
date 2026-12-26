import unittest
from window_check import account

class TestWindow(unittest.TestCase):
    def setUp(self):
        self.row=dict(t=5,active=True,cooldown=.2,learned=True,unlocked=False,
                      evading=False,protected=False,defensive=False)
        self.w=dict(start=5,aim=9,next=9,debit=7,through=11,declared_available=False,sample=[self.row])
        self.member=dict(controls=12,case='sample',presses=0,unchanged=[],forecasts=[self.w])
        self.doc=dict(rows=[self.member])
    def test_hit_with_no_dash(self):
        self.assertEqual(account(self.doc)['cooldown_entire'],1)
        self.assertNotIn('unspent_paid',account(self.doc))
    def test_available_hit(self):
        self.row.update(unlocked=True,cooldown=0)
        with self.assertRaises(ValueError):account(self.doc)
        self.w.update(declared_available=True)
        self.assertEqual(account(self.doc)['unspent_paid'],1)
        self.row.update(defensive=True)
        self.assertNotIn('unspent',account(self.doc))
    def test_unsupported_openings(self):
        for key,value in [('active',False),('evading',True),('protected',True),('learned',False)]:
            self.w['sample']=[self.row|dict(unlocked=True,cooldown=0)|{key:value}]
            self.assertNotIn('available',account(self.doc))
    def test_censor_and_early(self):
        self.w.update(next=None,through=10,debit=0)
        self.assertNotIn('known',account(self.doc))
        self.w.update(next=6,through=6)
        self.assertEqual(account(self.doc)['known'],1)
        self.assertNotIn('hit',account(self.doc))
    def test_missing_control(self):
        self.w['sample']=[]
        with self.assertRaises(ValueError):account(self.doc)
    def test_chained(self):
        self.member.update(presses=1,unchanged=[dict(at=7,ready=True,cooldown=.9,in_progress=True)])
        self.assertEqual(account(self.doc)['already_evading'],1)
        self.assertEqual(account(self.doc)['cooldown_began'],1)
        self.member['unchanged'][0]['at']=11
        with self.assertRaises(ValueError):account(self.doc)
if __name__=='__main__':unittest.main()
