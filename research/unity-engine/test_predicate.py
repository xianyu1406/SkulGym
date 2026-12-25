import unittest
from predicate_review import pair_checks,summarize
from predicate_trial import valuation

class CacheChecks(unittest.TestCase):
    def record(self,idx,mode):
        return dict(index=0,arm=mode,frame=55,round=idx,frequency=1000,ticks=80 if mode else 200,collections=1,calls=30,
              hits=22 if mode else 0,checked=22 if mode==1 else 0,incorrect=0,added=8 if mode else 0,overflow=0,random=1,
              matches=1,contexts=10,competitors=5,bits='1,2,3,4')
    def test_overlay_requires_original_expression(self):
        with self.assertRaises(RuntimeError):
            valuation('static bool Any(string str,string terms){return false;}')
    def test_crosswise_score(self):
        z=[self.record(i,k) for i,k in enumerate((0,2,2,0))]
        x=pair_checks(z,'paired')
        self.assertFalse(x['invalid'])
        self.assertAlmostEqual(x['paired'][0]['ratio'],.4)
        z[1]['bits']='1,2,3,5'
        self.assertTrue(pair_checks(z,'paired')['invalid'])
        with self.assertRaises(RuntimeError):pair_checks(z[:-1],'paired')
    def test_memo_counts_and_rollback(self):
        base=self.record(0,1)
        self.assertFalse(pair_checks([base],'audit')['invalid'])
        for m in [{'incorrect':1},{'checked':21},{'random':0},{'calls':29},{'matches':0}]:
            self.assertTrue(pair_checks([dict(base,**m)],'audit')['invalid'])
    def test_ineligible_without_active_events(self):
        self.assertFalse(summarize([],'audit')['may_proceed'])
        self.assertFalse(summarize([],'paired')['may_proceed'])
if __name__=='__main__':unittest.main()
