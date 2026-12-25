from confirmation_panel import choose,reference_options,create_job
from confirmation_review import compare
from unittest import TestCase

class CandidateSelection(TestCase):
    def inputs(self):
        stable={k:{'ab_minus_within':{'interval':[-.01,.02]}}for k in ('observable_drift','physics','terminal_disagreement')}
        x=dict(mode='paired',blocks=[{}]*24,rows=[{'issues':{}}],all_cases=dict(drift=stable,ratios=dict(common_rate=dict(interval=[1.01,1.03]))))
        y=dict(phase='factorial',observations=[{}]*16,by_arm={k:dict(issues=[],max_core_median_ms=t)for k,t in [('original',900.),('both',98.)]},
               contrast=dict(rate=dict(ratios=dict(both_vs_old=dict(estimate=1.03)))))
        return x,y
    def test_screen_has_no_automatic_deployment(self):
        a,b=self.inputs();z=choose(a,b)
        self.assertTrue(z['index'])
        self.assertEqual(z['transactions'],'both')
        self.assertEqual(reference_options('reference',z)['LAB_INDEX'],'off')
        self.assertEqual(reference_options('candidate',z)['LAB_INDEX'],'guarded')
        self.assertNotIn('--extra',create_job('t','c','p','candidate','stock',z))
        a['all_cases']['drift']['physics']['ab_minus_within']['interval']=[.01,.02]
        self.assertFalse(choose(a,b)['index'])
        b['by_arm']['both']['issues']=['pressure']
        self.assertFalse(choose(a,b)['material'])
    def test_no_rescoring_or_subset(self):
        a,b=self.inputs();a['rows'][0]['issues']={'unsupported':1}
        b['contrast']['rate']['ratios']['both_vs_old']['estimate']=1.
        self.assertFalse(choose(a,b)['material'])
    def test_measurements_and_zeros(self):
        def block(label,n,z,seconds):
            return dict(role=label,n=n,rates=dict(rate=n/seconds,combat=z/seconds),
                 batch=dict(n=n,counts={960:z},elapsed={960:seconds},f1000=None))
        q=[block('candidate',960,9,1.)]*2+[block('stock',960,0,2.)]*2
        info=compare({'c':q},'candidate','stock')
        self.assertIsNone(info['metrics']['combat']['registered'])
        self.assertAlmostEqual(info['metrics']['rate']['registered']['estimate'],2.,places=14)
        self.assertEqual(info['metrics']['common_combat']['missing'],1)
        self.assertIsNone(info['first_bounds']['c'])
