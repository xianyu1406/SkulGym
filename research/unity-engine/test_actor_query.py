import unittest
from actor_query import replace_queries,hook,modify_driver,query_source,here
from actor_query_trial import inspect
from tempfile import TemporaryDirectory
from pathlib import Path

class ObjectQuery(unittest.TestCase):
    def test_existing_host(self):
        old='static Bridge instance; internal static UnityEngine.SceneManagement.Scene HostScene { get { return instance.gameObject.scene; } } ActorReceipt.Open();ActorReceipt.Begin(instance,episodeFrame,room);ActorReceipt.Close();ActorReceipt.Close();'
        self.assertEqual(hook(old).count('HostScene'),1)
        self.assertEqual(hook(old).count('QueryAudit.Close();'),2)
    def test_only_supported_calls(self):
        code='var a=U.FindObjectsOfType<T>();var b=UnityEngine.Object.FindObjectsOfType(kind);var c=U.FindObjectsOfType<T>(true);'
        s,n=replace_queries(code,'Source')
        self.assertEqual(n,2)
        self.assertEqual(s,'var a=QueryAudit.Of<T>("Source");var b=QueryAudit.Of(kind,"Source");var c=U.FindObjectsOfType<T>(true);')
    def test_driver_is_additive(self):
        st=(here/'actor_study.py').read_text(encoding='utf8')
        patch=modify_driver(st)
        for z in ('validate_options(opt)','Guard()','c.open()','status=game.close()','source','2752','safety stop','sha(w/'):
            self.assertEqual(patch.count(z),st.count(z),z)
        self.assertEqual(patch.count('LAB_QUERY='),1)
        source=query_source((here/'support/QueryAudit.cs.in').read_text(encoding='utf8'))
        self.assertIn('if(enabled)return Search<U>',source)
        self.assertIn('if(enabled)return Search<T>',source)
    def test_sparse_checks_never_pass_as_all(self):
        with TemporaryDirectory()as raw:
            root=Path(raw)
            (root/'query-usage-000.tsv').write_text('kind\tattempts\tchecked\tused\nType\t20\t3\t17\n',encoding='utf8')
            for key,expected in [('guarded',True),('dual',False)]:
                (root/'query-outcome-000.tsv').write_text('mode\tsampled\tused\tfaults\tnativeAfter\tfirstFault\tsource\n'+key+'\t3\t17\t0\t0\t-1\t\n',encoding='utf8')
                self.assertEqual(inspect(root,key,True)['correct'],expected)
if __name__=='__main__':unittest.main()
