"""Boot interruption continuation is permitted only before ANY control was sent."""
from availability_close import continuation,methods,receipts,read,save,sha
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import json,time
from unittest.mock import patch

class IdleBoot(TestCase):
    def setUp(self):
        root=TemporaryDirectory();self.addCleanup(root.cleanup);self.root=Path(root.name)
        override=patch('availability_close.envroot',return_value=self.root);override.start();self.addCleanup(override.stop)
        work=self.root/'work';work.mkdir();recs=work/'original-receipts';recs.mkdir()
        jobs=[['old'+str(i),'--frames','235']for i in (1,2,3)]
        meta=dict(until=time.time()+120,driver='d',capacity='c',guard='g',versions={'agent':'b'},panel='panel',extra_design='conditions',audit=methods(),
             parent='actor',design='test-metrics',jobs=jobs,input_sha={j[0]:'tape'+str(i)for i,j in enumerate(jobs)},roles={j[0]:'trial'+str(i)for i,j in enumerate(jobs)})
        save(work/'original.json',meta);save(recs/'protocol.json',dict(protocol=sha(work/'original.json')))
        for i in (1,2):
            name='old'+str(i);d=self.root/'实验'/name;lane=d/'slot01';lane.mkdir(parents=True)
            boot=i==2
            with (d/'resources.jsonl').open('w',encoding='utf8')as f:
                print(json.dumps(dict(available=5000,free=9000,system_disk=16000,gpu_free=9000,pressure=['commit']if boot else[],
                    processes={'1':{'phase':'boot'if boot else'active'}})),file=f)
            save(d/'safety.json',dict(resources=sha(d/'resources.jsonl'),no_clients=True,save_unchanged=True,original_binaries_unchanged=True,admissions=1,
                 faults=[dict(why="rapid pressure ['commit_burst']")]if boot else[]))
            save(lane/'exit.json',dict(profile_same=True,exited=True,forced=boot))
            if not boot:save(d/'timing.json',dict(frames=235))
            save(recs/(name+'.json'),dict(label=name,exit=int(boot),wall=5.,hashes={p.name:sha(p)for p in d.glob('*.json')}))
    def test_unstarted_only(self):
        continuation('original','continuation')
        result=read(self.root/'work/continuation.json')
        self.assertEqual(list(result['correspondence'].values()),['old2','old3'])
        self.assertEqual([result['input_sha'][j[0]] for j in result['jobs']],['tape1','tape2'])
        self.assertEqual(result['history']['old1']['n'],235)
        self.assertEqual(result['history']['old2']['n'],0)
    def test_refuse_if_ready(self):
        f=self.root/'实验/old2/slot01/ready.json';save(f,dict(ok=True))
        with self.assertRaises(RuntimeError):continuation('original','other')
        self.assertFalse((self.root/'work/other.json').exists())
    def test_unaccounted_directory(self):
        (self.root/'实验/old3').mkdir()
        with self.assertRaises(RuntimeError):receipts('original')
