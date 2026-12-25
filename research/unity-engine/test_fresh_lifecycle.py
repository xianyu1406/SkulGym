from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from sample_lab import configure
from isolated_collection import children,grouped
from engine_run import save,sha
from isolated_intervals import summarize

class Rotation(TestCase):
    def test_new_names_same_controller(self):
        p=configure('session','builder','castle',120000,3,'required')
        q=list(children(p))
        self.assertEqual([z.label for z in q],['session_s00','session_s01','session_s02'])
        self.assertTrue(all((z.slots,z.repeats,z.frames,z.extra)==(1,1,120000,p.extra)for z in q))
        self.assertTrue(all(z.extra is not p.extra for z in q))
        self.assertEqual(p.repeats,3)
    def test_partial_keeps_failed_child(self):
        with TemporaryDirectory()as temp,patch('isolated_collection.envroot',return_value=Path(temp)):
            base=Path(temp);p=base/'work';p.mkdir()
            names=['run_s00','run_s01','run_s02']
            plan=p/'isolated_run.json';save(plan,dict(key='run',children=names))
            one=base/'实验'/names[0];one.mkdir(parents=True);(one.parent/names[1]).mkdir()
            for k in ['safety','timing']:save(one/(k+'.json'),{})
            receipt=dict(safety=sha(one/'safety.json'),timing=sha(one/'timing.json'),study=sha(plan),seconds=7.)
            save(p/(names[0]+'.receipt.json'),receipt)
            def read_ok(name):
                return dict(tag=name,formal_training_allowed=False,sampling_issues=[],episodes=[1],input_count=120,native_warnings={})
            status=grouped('run',read_ok)
            self.assertEqual(status['verified_segments'],1)
            self.assertEqual(status['sampling_issues'],[['run_s01','not verified'],['run_s02','not started']])
            self.assertFalse(status['formal_training_allowed'])
            (one/'safety.json').write_text('changed')
            with self.assertRaises(RuntimeError):grouped('run',read_ok)
    def test_wall_time_not_sum_of_fps(self):
        def make(seconds,frames):
            return dict(issues=[],label='z',peak_private=2,peak_total=4,max_sample_gap=.3,caps={'free':6},boot={'median':2},reset={'median':1},
               clients=2,elapsed=seconds,active=seconds-1.,inputs=frames,fighting=20,physics=frames,callback=frames,cpu_seconds=4,sample_count=9,
               terminals={'budget':2},exceptions={},queries={})
        x=summarize([make(2,100),make(8,100)])
        self.assertEqual(x['results']['inputs_per_active'],25)
        self.assertEqual(x['results']['inputs_per_elapsed'],20)
        self.assertEqual(x['results']['fighting_per_elapsed'],4)
        self.assertEqual(x['restarts'],2)
