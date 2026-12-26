import copy,unittest
from campaign_ledger import tally

def trial():
    first=dict(ordinal=1,source='a'*64,game_result=True,continued=True,planned=0,terminal='victory',
               health=12,success=False,controller_frames=5000,cold_verified=True)
    for k,value in [('witch',4),('rescue',3),('gear',7),('tutorial',True),('wins',0)]:
        first[k+'_before']=first[k+'_after']=value
    first['wins_after']=1
    second={**first,'ordinal':2,'source':'b'*64,'success':True,'wins_before':1,'wins_after':2,'continued':False,'planned':1}
    one=dict(minima=dict(free=12000,available=8800,system_disk=16000,gpu_free=5100),peak=1024,cpu=3,elapsed=7,samples=30)
    return dict(start='progress',receipt='c'*64,attempts=[first,second],limit=2,guards=[one.copy()for _ in range(5)],met=True)

class Campaign(unittest.TestCase):
    def test_victories_and_objectives(self):
        x=tally([trial()])
        self.assertEqual((x['clients'],x['attempts'],x['victories'],x['met']),(5,2,2,1))
        q=trial();q['met']=False;q['attempts'][1].update(terminal='death',game_result=False,health=0,success=False,wins_after=1)
        self.assertEqual(tally([q])['met'],0)
    def test_stop_on_missing_reopen(self):
        for key,new in [('cold_verified',False),('wins_before',0),('witch_before',0),('rescue_before',1),
                 ('wins_after',1),('game_result',False),('source','a'*64),('success',False),('controller_frames',0)]:
            q=trial();q['attempts'][1][key]=new
            with self.assertRaises(ValueError,msg=key):tally([q])
        q=trial()
        with self.assertRaises(ValueError):tally([q,copy.deepcopy(q)])
        q['guards'].pop()
        with self.assertRaises(ValueError):tally([q])
if __name__=='__main__':unittest.main()
