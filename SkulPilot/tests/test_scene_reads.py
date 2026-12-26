from pathlib import Path
import tempfile,unittest
from pilot.guard_runtime import select,worker_args
from pilot.scene_reads import setup,receipt,record

class NativeObservation(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.p=Path(temp.name).absolute()
    def make(self,mode='guarded',used=12,faults=0):
        (self.p/'query-outcome-000.tsv').write_text(
            'mode\tsampled\tused\tfaults\tnativeAfter\tfirstFault\tsource\n'
            f'{mode}\t4\t{used}\t{faults}\t0\t-1\t\n',encoding='utf8')
        (self.p/'query-usage-000.tsv').write_text(
            f'kind\tattempts\tchecked\tused\nActor\t{used+2}\t2\t{used}\nOffer\t2\t2\t0\n',encoding='utf8')
    def test_cannot_enable_from_inherited_env(self):
        for x in (None,'standard','guarded','single'):
            env={'PILOT_SCENE_READ':'guarded'};setup(env,x)
            self.assertNotIn('PILOT_SCENE_READ',env)
        for x in ('scene-check','scene'):
            with self.assertRaises(RuntimeError):setup({},x)
            with self.assertRaises(ValueError):worker_args(x,True)
            self.assertEqual(worker_args(x,False),worker_args('single',False))
            env=dict(PILOT_LOG=str(self.p),PILOT_NATIVE='copy')
            setup(env,x)
            self.assertEqual(env['PILOT_SCENE_READ'],'dual' if x=='scene-check' else 'guarded')
    def test_compare_vs_candidate(self):
        self.make()
        t=receipt(self.p,'guarded')
        self.assertTrue(t['verified'])
        self.assertEqual((t['compared'],t['candidate'],t['calls']),(4,12,16))
        self.assertFalse(receipt(self.p,'dual')['verified'])
        self.make(mode='dual')
        self.assertFalse(receipt(self.p,'dual')['verified'])
        self.make(mode='dual',used=0)
        self.assertTrue(receipt(self.p,'dual')['verified'])
    def test_error_and_partial_log(self):
        self.assertFalse(receipt(self.p,'guarded')['verified'])
        self.make(faults=1)
        self.assertFalse(receipt(self.p,'guarded')['verified'])
        self.make()
        with (self.p/'query-usage-000.tsv').open('a',encoding='utf8')as f:f.write('Actor\t1\t1\t0\n')
        self.assertFalse(receipt(self.p,'guarded')['verified'])
        (self.p/'query-usage-000.tsv').write_text('kind\nActor\n',encoding='utf8')
        self.assertFalse(receipt(self.p,'guarded')['verified'])
    def test_only_opt_in_records_evidence(self):
        self.make()
        d={}
        with select('single'):record(self.p,d)
        self.assertEqual(d,{})
        with select('scene'):record(self.p,d)
        self.assertTrue(d['scene_reads']['verified'])
if __name__=='__main__':unittest.main()
