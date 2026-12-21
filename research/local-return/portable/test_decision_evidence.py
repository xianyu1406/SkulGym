"""Contracts and perturbation tests. Synthetic tokens are not claims about a game."""
from decision_evidence import *
import unittest,copy
def example():
    rows=[dict(tick=i,scope='arena',live=True,ms=i*10.0,sent=['move'],
               read=False,executing=False,queued=None,released=None) for i in range(8)]
    rows[1]['sent']=['move','brace'];rows[2]['read']=True;rows[4]['executing']=True
    return dict(schema=VERSION,episode='a',scope='arena',unit='warm',request='proposal1',tick=1,
         branch='protect',token='brace',ruling='admit',prior_option=['use'],signals={'contact':.3},
         stages=[dict(name='initial',command=['use'])],response_ticks=5,frames=rows,effects=[
             dict(metric='harm',unit='points',horizon=20,status='censored',value=None)])
def delayed(delay=1):
    e=example();rows=e['frames']
    rows[1].update(sent=['move'],queued='pending')
    rows[2]['read']=False;rows[1+delay].update(sent=['move','brace'],released='pending')
    rows[2+delay]['read']=True
    return e
class EvidenceTests(unittest.TestCase):
    def status(self,event,entry):self.assertEqual(evaluate([event])[0]['status'],entry)
    def test_complete(self):
        row=evaluate([example()])[0]
        self.assertEqual((row['path'],row['dispatch'],row['transition_tick']),('immediate',1,4))
        self.assertEqual(summary([row])['protect']['response'],1)
    def test_queue(self):
        for d in (1,2):
            row=provisional(delayed(d));self.assertEqual((row['path'],row['dispatch'],row['transition']),('scheduled',1+d,True))
    def test_proximity_not_a_ticket(self):
        x=delayed();x['frames'][1]['queued']=None
        self.status(x,'no_proven_dispatch')
    def test_competing(self):
        x=delayed();x['frames'][2]['released']='later'
        self.status(x,'unlinked_command')
        x=example();x['frames'][3]['sent'].append('brace')
        self.status(x,'competing_command')
    def test_queue_continuity(self):
        x=delayed(2);x['frames'][2]['scope']='other'
        self.status(x,'queue_censored')
        x=delayed(2);x['frames'][2]['queued']='newer'
        self.status(x,'superseded')
        x=delayed(2);x['frames'][3]['sent']=[]
        self.status(x,'queue_without_command')
    def test_terminal(self):
        x=example();x['frames']=x['frames'][:2]
        self.status(x,'read_censored')
        x=example();x['frames']=x['frames'][:4]
        self.status(x,'response_censored')
        x=example();x['frames'][4]['executing']=False
        self.status(x,'no_start_in_window')
        self.assertIs(provisional(x)['transition'],False)
    def test_readback(self):
        x=example();x['frames'][2]['read']=None
        self.status(x,'read_unknown')
        x['frames'][2]['read']=False
        self.status(x,'read_negative')
        self.assertIsNone(provisional(x)['transition'])
    def test_persistent(self):
        x=example();x['frames'][0]['sent'].append('brace')
        self.status(x,'already_held')
        x=example();x['frames'][1]['executing']=True
        self.status(x,'response_already_active')
    def test_movement_kept(self):
        x=example();x['ruling']='reject'
        self.status(x,'rejected')
        self.assertTrue(provisional(x)['raw'])
        self.assertIsNone(provisional(x)['dispatch'])
    def test_censor_scope(self):
        for k in (2,3,4):
            x=example();x['frames'][k]['scope']='elsewhere'
            self.assertIsNone(provisional(x)['transition'])
    def test_collision(self):
        x=example();y=copy.deepcopy(x);y.update(request='other',branch='another')
        a=evaluate([x,y]);self.assertEqual({r['status']for r in a},{'disputed_dispatch'})
        self.assertEqual(a,list(reversed(evaluate([y,x]))))
    def test_duplicate(self):
        x=example()
        with self.assertRaises(ValueError):evaluate([x,x])
        y=copy.deepcopy(x);y.update(request='other');y['frames'][2]['read']=False
        with self.assertRaises(ValueError):evaluate([x,y])
    def test_missing(self):
        x=example();del x['frames'][0];self.status(x,'missing_predecessor')
        x=example();del x['frames'][2];self.status(x,'read_censored')
        x=example();del x['frames'][3];self.status(x,'response_censored')
    def test_time_rescaling(self):
        x=example();a=provisional(x)
        for row in x['frames']:row['ms']=500+row['ms']*80
        b=provisional(x)
        for k in ('proposal_clock','dispatch_clock'):a.pop(k);b.pop(k)
        self.assertEqual(a,b)
    def test_tokens(self):
        x=example();a=summary(evaluate([x]))
        x['token']='activate'
        for s in x['frames']:s['sent']=['activate'if k=='brace'else k for k in s['sent']]
        self.assertEqual(summary(evaluate([x])),a)
    def test_wall_reversal(self):
        x=example();x['frames'][5]['ms']=1.
        with self.assertRaises(ValueError):evaluate([x])
    def test_window_future(self):
        x=example();a=provisional(x)
        x['effects'][0].update(status='observed',value=1000)
        self.assertEqual(a,provisional(x))
        x['effects'][0].update(status='censored')
        with self.assertRaises(ValueError):evaluate([x])
    def test_resource_revision(self):
        before=dict(scope='isolated',revision=2,values={'level':1})
        plan=dict(scope='isolated',revision=2,values={'level':2})
        end=dict(scope='isolated',revision=3,values={'level':2})
        observed=target_state(before,plan,end)
        self.assertTrue(observed['matches']);self.assertIsNone(observed['confirmed_command'])
        self.assertEqual(observed['attributes']['level'],'newly_satisfied')
        for invalid in (dict(end,scope='another'),dict(end,revision=2)):
            with self.assertRaises(ValueError):target_state(before,plan,invalid)
        self.assertIsNone(target_state(before,plan,dict(end,values={}))['matches'])
    def test_new_context(self):
        x=example();x['tick']=0;x['frames'][0]['sent']=['brace']
        self.status(x,'missing_predecessor')
        x['released_at_reset']=True;x['frames'][1]['read']=True
        self.status(x,'observed_start')
if __name__=='__main__':unittest.main()
