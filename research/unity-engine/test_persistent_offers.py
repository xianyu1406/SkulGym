import unittest
from persistent_offers import reconcile

class Receipts(unittest.TestCase):
    def series(self,debit=4,used=True,kept=True,extra=False):
        event='Item|a';offer=event+'|ab|c'
        states=[]
        for tick in range(4):
            states.append(dict(frame=tick,room=1,darkQuartz=10 if tick<3 else 10-debit,
               held=2048 if tick==2 and used else 0,sampled=(1<<18)-1,
               objectIds=[2],currency=['DarkQuartz'],prices=[4 if tick<3 else 0],
               stock=[offer],unlocked=[]if tick<3 else[event]))
        if extra:states[2]['darkQuartz']=12
        bid=dict(price=4,id=2,index=7,offer=offer,value=6,action='unlock a',reason='sample',currency='DarkQuartz')
        query=dict(frame=1,room=1,quartz=10,chosen='act unlock a',bids=[bid])
        return reconcile(states,[query],[0,2048 if used else 0,0,0],[],[event],[event] if kept else [])
    def test_success(self):
        q=self.series()
        self.assertEqual(q['confirmed'],['Item|a'])
        self.assertEqual((q['summary']['debit'],q['summary']['reindexed'],len(q['offers'])),(4,1,1))
        self.assertEqual(len(q['offers'][0]['states']),3)
    def test_mismatched(self):
        for kw in (dict(debit=3),dict(used=False),dict(kept=False),dict(extra=True)):
            q=self.series(**kw)
            self.assertFalse(q['confirmed'])
            self.assertFalse(q['actions'][0]['strong'])
