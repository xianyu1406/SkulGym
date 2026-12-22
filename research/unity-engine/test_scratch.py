"""Ensure learner work is real, bounded and never changes the supplied weights."""
from pathlib import Path
import tempfile,time
from unittest import TestCase
import numpy as np
from scratch import algo,Online,independently_check,Scratch,sha

class Streaming(TestCase):
    def test_stream(self):
        rng=np.random.default_rng(32029)
        with tempfile.TemporaryDirectory()as lab:
            root=Path(lab).resolve();file=root/'synthetic.json'
            shapes=((48,64),(48,),(24,48),(24,),(4,24),(4,))
            weights=[(rng.standard_normal(d)*.02).astype('<f4') for d in shapes]
            algo.export(file,weights)
            identity=sha(file);fingerprints=[]
            for threaded in (False,True):
                stream=root/('stream%d.f32'%int(threaded));consumer=Online(stream,file,threaded,128)
                a=np.zeros((701,56),dtype='<f4')
                a[:,47]=np.arange(len(a))*3
                a[155:,47]+=57;a[470:,48]=1
                a[:,50]=1;a[:,45]=np.arange(len(a))//30
                a[80:143,40]=1;a[187:192,49]=32
                a[:,0]=np.sin(np.arange(len(a))*.001)
                k=0
                for extent in (2,4,10,19,50,300,1,315):
                    with stream.open('ab')as f:f.write(a[k:k+extent].tobytes())
                    k+=extent;consumer.poll()
                stats=consumer.finish()
                self.assertEqual(stats['raw_samples'],701)
                self.assertGreater(stats['updates'],2)
                self.assertNotEqual(stats['initial'],stats['scratch_hash'])
                self.assertEqual(identity,sha(file))
                independently_check(stream,file,stats)
                fingerprints.append(stats['scratch_hash'])
            self.assertEqual(*fingerprints)
            q=Scratch(file,128);bad=np.zeros((10,56),dtype='<f4')
            with self.assertRaises(RuntimeError):q.feed(bad.tobytes(),time.perf_counter())
            self.assertEqual(identity,sha(file))
