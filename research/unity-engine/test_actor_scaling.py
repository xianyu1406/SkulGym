import unittest,copy
from actor_scaling import compare_groups,evaluate,SCHEMA

def group(n,id0):
    lanes=[dict(slot=i+1,start=i*.125,end=1+i*.125,n=60,fixed=60,observed=40,samples_with_forecasts=32,cpu=.25,
        terminal='budget',verified=True,actions='a'*64,frame_log='%064x'%(id0*100+i))for i in range(n)]
    window=1+(n-1)*.125
    return dict(case='scene',width=n,applied=dict(depth=1,gap=0,width=n,placement='same'),
       proof='%064x'%id0,comparable=True,source_actors=True,minima=dict(available=12000),
       percentiles=dict(mean=1200,p95=2400,p99=4000),group_private=640*n,peak=710,lanes=lanes,
       inclusive=4.,dispatch=5.,rate=n*60/window,cold=n*15,active=window,overlap=(2-window)/window,
       cpu=.25*10000/60,frames=60*n,forecast=32*n)
class ActorScaling(unittest.TestCase):
    def setUp(self):
        self.r=[group(1,1),group(2,2),group(2,3),group(1,4)]
    def test_span_and_cold(self):
        z=compare_groups(self.r)
        self.assertEqual((z['clients'],z['frames'],z['forecasts']),(6,360,192))
        a=z['tables']['scene']['2']
        self.assertAlmostEqual(a['exposed'],80/1.125)
        self.assertAlmostEqual(a['efficiency'],1/1.125)
        self.assertAlmostEqual(a['concurrency'],2/1.125)
        self.assertEqual(a['cold'],30)
        self.assertEqual(a['dispatch'],24)
        self.assertAlmostEqual(a['all_active'],.875/1.125)
    def test_forged_summary(self):
        d=dict(groups=self.r,summary=compare_groups(self.r),replicas=2,program='d'*64,
            player='f'*40,schema=SCHEMA,sources=['e'*64])
        evaluate(d)
        d['summary']['tables']['scene']['2']['cold']=d['summary']['tables']['scene']['2']['active']
        with self.assertRaises(ValueError):evaluate(d)
    def test_no_duplicates_or_selection(self):
        for r in [self.r[1:],self.r*2,[self.r[0],self.r[1],self.r[2],self.r[0]]]:
            with self.assertRaises(ValueError):compare_groups(r)
        for key,x in [('active',.5),('dispatch',1.),('rate',-1),('comparable',False),('frames',40),
                      ('source_actors',False),('proof',''),('peak',float('nan')),('cpu',0)]:
            r=copy.deepcopy(self.r);r[1][key]=x
            with self.assertRaises(ValueError,msg=key):compare_groups(r)
    def test_bad_trajectory_or_window(self):
        for key,x in [('actions','4'*64),('frame_log',self.r[0]['lanes'][0]['frame_log']),
                ('verified',False),('terminal','defeat'),('n',30),('fixed',0),('samples_with_forecasts',0),
                ('observed',0),('cpu',float('inf')),('slot',1),('start',-5),('end',10)]:
            r=copy.deepcopy(self.r);r[1]['lanes'][1][key]=x
            with self.assertRaises(ValueError,msg=key):compare_groups(r)
if __name__=='__main__':unittest.main()
