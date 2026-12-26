from arrival_contract import Span,summarize,matched,enclose
import unittest

def row(n=0,status='clear',via=None,wall=100,case='A'):
    return dict(case=case,repeat=n,status=status,wall=wall,
           via=via if via is not None else [[1,4],[10,15],[95,100]])

class Progress(unittest.TestCase):
    def test_censor(self):
        a=row(1,'failure',[[1,5],None,None],50)
        b=row(2,'limit',[[1,4],None,None],80)
        c=row(3,'halt',[None,None,None],10)
        d=row(4,'technical',[None,None,None],115)
        e=row(5,'unstarted',[None,None,None],0)
        data=summarize([row(),a,b,c,d,e],97)
        self.assertEqual(data['closed'],2)
        self.assertEqual(data['unresolved'],4)
        self.assertEqual(data['counts']['failure'],1)
        self.assertEqual(data['by_deadline'],[0,5])
        self.assertEqual(data['observed_wall'],355)
        self.assertIsNone(data['targets'][0]['all_median'])
        self.assertEqual(summarize([row(),a,b,c,d,e],101)['by_deadline'],[1,5])
        self.assertEqual(summarize([dict(d,observed_through=102)],101)['by_deadline'],[0,0])
    def test_boundaries(self):
        bounds=enclose([(80,1.5),(170,2.1),(250,3.1)],[(1,0,False),(85,1,False),(94,1,False),(250,3,True)],3)
        self.assertEqual(bounds,[Span(0.,2.1),None,Span(1.5,3.1)])
        for bad in [[(20,1,True)],[(70,2,False),(80,1,False)],[(250,3,False)],[(42,1,False),(38,2,False)]]:
            with self.assertRaises(ValueError):enclose([(75,1.5),(250,3)],bad,3)
    def test_denominator(self):
        ordinary=[row(1),row(2),row(1,case='B')]
        changed=[row(1,case='B'),row(1,via=[[1,3],[6,10],[47.5,50]]),row(2,via=[[1,3],[6,10],[47.5,50]])]
        out=matched(ordinary,changed,60);x=out['paired'][-1]
        self.assertAlmostEqual(x['base_over_variant'][0],.95*(2.**.5))
        self.assertAlmostEqual(x['base_over_variant'][1],(2.**.5)/.95)
        y=matched(ordinary,[*changed[:-1],row(2,'failure',[[1,3],[6,10],None])],60)
        self.assertIsNone(y['paired'][-1]['base_over_variant'])
        self.assertEqual(y['paired'][-1]['both'],2)
        self.assertIsNotNone(y['paired'][0]['base_over_variant'])
    def test_refuse(self):
        for a in [row(wall=float('inf')),row(wall=False),row(status='halt'),row(wall=50),row(via=[None,None,None]),dict(row(),observed_through=110)]:
            with self.assertRaises(ValueError):summarize([a],120)
        with self.assertRaises(ValueError):matched([row()],[row(2)],120)
        with self.assertRaises(ValueError):matched([row(),row()],[row(),row(2)],200)
        with self.assertRaises(ValueError):matched([row()],[row(via=[[92,100]])],200)
    def test_zero_lower(self):
        u=matched([row()],[row(via=[[0,2],[12,13],[95,100]])],60)
        self.assertIsNone(u['paired'][0]['base_over_variant'])

if __name__=='__main__':unittest.main()
