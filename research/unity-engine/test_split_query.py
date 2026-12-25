import unittest
import numpy as np
from split_query import native_path,verify_mode,params
from split_review import admit
from long_profile import row,combine
from unittest.mock import patch

class SplitValidation(unittest.TestCase):
    def test_independent_fallback(self):
        pattern='''if(!enabled||SceneIndex.fallback){if(SceneIndex.fallback)SceneIndex.nativeAfter++;target.Clear();target.UnionWith(QueryAudit.Of<T>("SceneIndex"));return;}
            if(tick==0)callsSinceCheck=0;
            if(check)oracle=QueryAudit.Of<T>("SceneIndex");
            seen.UnionWith(U.FindObjectsOfType<T>(true));'''
        src=native_path(pattern)
        self.assertEqual(src.count('QueryAudit.Of<T>'),1)
        self.assertIn('if(check)oracle=U.FindObjectsOfType<T>();',src)
        self.assertNotIn('QueryAudit',src.split('if(SceneIndex.fallback)')[1])
        self.assertIn('if(all)callsSinceCheck=15;',src)
        with self.assertRaises(RuntimeError):native_path(src)
    def test_settings_are_disjoint(self):
        self.assertEqual(params('native_checks')['LAB_QUERY'],'dual')
        self.assertEqual(params('native_checks')['LAB_INDEX'],'audit')
        a=params('typed');b=params('split')
        self.assertEqual({k for k in b if a[k]!=b[k]},{'LAB_INDEX'})
        g='''if(SceneIndex.on&&((Environment.GetEnvironmentVariable("LAB_QUERY")??"off")!="off"))
                throw new InvalidOperationException("two query paths cannot serve as each other's oracle");'''
        self.assertIn('SceneIndex.shadow&&typedMode=="dual"',verify_mode(g))
        with self.assertRaises(KeyError):params('release')
    def test_no_implicit_permission(self):
        def all_ok():
            return [dict(condition='native_checks',pool={'sampled':12,'used':0},
                    typed={'sampled':7,'used':0},issues={})for _ in range(7)]
        good=all_ok();self.assertTrue(admit(good))
        self.assertFalse(admit(good[:-1]))
        for k in ['typed','pool']:
            bad=all_ok();bad[5][k]['used']=1
            self.assertFalse(admit(bad))
            bad=all_ok();bad[2][k]['sampled']=0
            self.assertFalse(admit(bad))
        bad=all_ok();bad[3]['issues']['gap']=1
        self.assertFalse(admit(bad))
    def test_finite_timer_accounting(self):
        class Fake:
            layout={'detail':True}
            num=10
            frequency=1e6
            end={'wall':.00105}
            slot=__import__('pathlib').Path('test')
            def __call__(self,k):
                vals={'stamp':np.arange(10)*100.,'total':90.,'agentTotal':50.,'observe':22.,'decide':14.,'record':8.}
                return np.ones(10)*vals.get(k,1.)
        with patch('long_profile.sha',return_value='mock'):
            m=row(Fake())
        x=combine([m,m])
        self.assertEqual(x['inputs'],20)
        self.assertAlmostEqual(x['breakdown']['outside_window']['micros'],15.)
        self.assertAlmostEqual(x['breakdown']['agent_other']['micros'],6.)
        self.assertAlmostEqual(x['breakdown']['engine_window']['micros'],40.)
        self.assertEqual(x['groups']['collection_count']['n'],0)
if __name__=='__main__':unittest.main()
