import unittest
from press_contract import Press,audit,alternative_times,single

def run(events,**settings):
    args=dict(precision='binary32',threshold=.5,inclusive=False);args.update(settings)
    return audit(events,**args)

class ButtonEvidence(unittest.TestCase):
    def test_boundaries_and_precision(self):
        x=[Press(0,1,1.,False),Press(30,1,1.5,False)]
        self.assertEqual(run(x)['counts']['flag_mismatch'],0)
        self.assertEqual(run(x,inclusive=True)['counts']['flag_mismatch'],1)
        self.assertIsNone(run(x)['sensitivity'])
    def test_disagreement_near_power_of_two(self):
        origin=single(3.8031242)
        ticks=[61189,61219]
        x=[Press(t,0,alternative_times(origin,t,60)[1],j==1)for j,t in enumerate(ticks)]
        a=run(x,origin=origin,frequency=60)
        self.assertTrue(a['complete'])
        self.assertEqual(a['sensitivity']['distinct_predictions'],1)
        self.assertEqual(a['sensitivity']['step_first_flag'],1)
        self.assertEqual(a['sensitivity']['round_end_flag'],0)
    def test_missing_is_not_reconstruction(self):
        x=[Press(i,0,x,False)for i,x in enumerate([1.,None,2.])]
        a=run(x,origin=1.,frequency=60)
        self.assertFalse(a['tested'])
        self.assertEqual(a['counts']['unknown_interval'],2)
        self.assertEqual(a['sensitivity']['timestamps_tested'],2)
    def test_rollback_and_history(self):
        x=[Press(0,0,20.,False),Press(1,0,1.,True),Press(2,0,1.25,False,True),Press(3,0,1.5,None)]
        a=run(x)
        self.assertFalse(a['complete'])
        self.assertEqual(a['counts']['backwards_flagged'],1)
        self.assertEqual(a['counts']['history_clears'],1)
        self.assertEqual(a['counts']['unlabelled_interval'],1)
    def test_duplicates_and_precision_rejection(self):
        item=Press(4,1,1.,False)
        for x in ([],[item,item],[item,Press(1,0,1.,False)],[Press(4,0,.1,False)],
                  [Press(0,0,float('nan'),False)],[Press(2,1,1.,1)]):
            with self.assertRaises(ValueError):run(x)
        self.assertFalse(run([Press(4,0,.1,False)],precision='binary64')['tested'])
    def test_independence_and_limits(self):
        r=run([Press(0,0,1.,False),Press(0,1,1.,False),Press(1,1,1.25,True)])
        self.assertEqual(r['counts']['pairs'],1)
        self.assertTrue(r['tested'])
        for d in ({'threshold':0},{'origin':0.},{'origin':0.,'frequency':-1},{'precision':'unknown'}):
            with self.assertRaises(ValueError):run([Press(0,1,1.,False)],**d)
if __name__=='__main__':unittest.main()
