"""No game, personal profile, live sensors or system changes."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pilot import client,guard_runtime as host

class SyntheticFloor:
    commit=4352;ram=6144;instance=2048;data_disk=6144
    def reasons(self,s,starting,base_page):
        return ['floor']if not s['hardware'] else []

class GuardTests(unittest.TestCase):
    def setUp(self):
        self.g=SyntheticFloor()
        self.s=dict(hardware=True,available=16000,free=17700,limit=41000,page_total=8000,cpu=5,storage={"D":8192})
    def test_stability(self):
        self.assertFalse(host.admission([self.s]*8,self.g))
        for k,bad in [('storage',{'D':6300}),('free',10000),('available',8800),('limit',150000),('cpu',60),('hardware',False),('page_total',8001)]:
            with self.subTest(k=k):self.assertTrue(host.admission([self.s]*7+[dict(self.s,**{k:bad})],self.g))
        self.assertTrue(host.admission([self.s]*7,self.g))
        self.assertIn('unstable commit',host.admission([self.s]*7+[dict(self.s,available=15500)],self.g))
    def test_local(self):
        self.assertIsNone(host.configuration())
        with host.select('single'):
            self.assertEqual(host.configuration()[0],'single')
            with host.select('standard'):self.assertIsNone(host.configuration())
            self.assertEqual(host.configuration()[0],'single')
        self.assertIsNone(host.configuration())
        self.assertEqual(host.worker_args('guarded',False),[])
        self.assertEqual(host.worker_args('single',False),['-job-worker-count','1'])
        with self.assertRaises(ValueError):host.worker_args('single',True)
    def test_original_preserved(self):
        g=client.Session()
        self.assertIsNone(g._watcher)
        g.client=Mock()
        g.client.call.return_value={'ok':True}
        self.assertEqual(g.call('status'),{'ok':True})
    def test_fail_closed(self):
        g=client.Session();g.client=Mock();watch=Mock()
        g._watcher=watch
        watch.check.side_effect=RuntimeError('resource test')
        with self.assertRaises(RuntimeError):g.call('status')
        g.client.call.assert_not_called()
        g.close();g.close()
        watch.close.assert_called_once()
    def test_retire_after_cleanup_failure(self):
        g=client.Session();w=Mock();g._watcher=w
        with patch.object(g,'_close_owned',side_effect=RuntimeError('test')):
            with self.assertRaises(RuntimeError):g.close()
        w.close.assert_called_once()
    def test_missing_observations(self):
        g=client.Session();watch=Mock();g._watcher=watch;g.client=Mock()
        watch.check.side_effect=[None,RuntimeError('late stop')]
        with self.assertRaises(RuntimeError):g.call('observe')
        g.client.call.assert_called_once_with('observe')
if __name__=='__main__':unittest.main()
