from campaign_progress import combine,validate
from progress_report import render
import unittest,copy

def case():
    zero=dict(tutorial=False,normal=False,wins=0,defeats=0,rescues=0,gear=0,witch=0,quartz=0,continued=False)
    first=dict(zero,tutorial=True,defeats=1,gear=1,quartz=75,rescues=1)
    last=dict(first,normal=True,rescues=15,witch=1)
    h=dict(cpu=1.,seconds=2.,peak=64.)
    run1=dict(step=1,episode='dead',checkpoint='closed',initial=zero,fresh=first,verified=True,difficulty=-1,
        met=False,event=False,new_gear=['x'],n=555,terminal='death',
        samples=[[0,'Tutorial',1,100,100,0,0,0,0],[360,'Chapter1',2,34,100,68,28,1,0],[555,'Chapter1',2,0,100,110,35,1,0]])
    run2=dict(run1,episode='done',checkpoint='new',initial=first,fresh=last,met=True,event=True,new_gear=[],
        terminal='victory',n=360,samples=[[0,'Castle',1,100,100,0,0,1,0],[360,'Chapter5',22,77,126,100,680,15,5]])
    return dict(schema='native-objectives/v1',sessions=[dict(episodes=[a],goal='objective',player='locked',
        guards=[h,h,h],index=i+1,input='closed'if i else None)for i,a in enumerate((run1,run2))],goal='objective',player='locked')
class PersistentTrace(unittest.TestCase):
    def test_step_and_sequence(self):
        doc=case();v=combine(doc)
        self.assertEqual((v['launches'],v['plays'],v['levels'],v['controls']),(6,2,1,915))
        self.assertTrue(v['met']);self.assertEqual(len(v['rescues']),4)
        doc['summary']=v
        text=render(doc)
        self.assertIn('class="range"',text)
        self.assertNotIn('@@',text)
        self.assertNotIn('http:',text)
        self.assertNotIn('"checkpoint":',text)
    def test_gaps_or_nonterminal_credit(self):
        for path,value in [('input','unknown'),('player','retrained'),('goal','new'),('index',7)]:
            data=case();data['sessions'][1][path]=value
            with self.assertRaises(ValueError):combine(data)
        for field,value in [('n',380),('difficulty',1),('episode','dead'),('met',False),('verified',False),('event',False)]:
            data=case();data['sessions'][1]['episodes'][0][field]=value
            with self.assertRaises(ValueError):combine(data)
    def test_progression_must_be_continuous(self):
        d=case();d['sessions'][1]['episodes'][0]['initial']=dict(d['sessions'][1]['episodes'][0]['initial'],quartz=6000)
        with self.assertRaises(ValueError):combine(d)
        d=case();d['sessions'][0]['episodes'][0]['samples'][1][0]=415
        with self.assertRaises(ValueError):combine(d)
if __name__=='__main__':unittest.main()
