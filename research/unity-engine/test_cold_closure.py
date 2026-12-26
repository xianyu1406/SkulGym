from pathlib import Path
from engine_run import save,read,sha
from closure import audit,peer_aborted
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest,json,io,contextlib

class Admission(unittest.TestCase):
    def test_unlaunched_sibling(self):
        with TemporaryDirectory()as tmp:
            d=Path(tmp)/'slot06';d.mkdir()
            x=dict(exited=True,profile_same=True,removed=True,forced=False,error='',code=None)
            save(d/'exit.json',x);save(d/'failure.json',dict(kind='RuntimeError',message='lab stopped measured'))
            fault=[dict(why='slot 5 RuntimeError')]
            self.assertFalse(peer_aborted(d,x,{5},[]))
            self.assertFalse(peer_aborted(d,dict(x,code=0),{5},fault))
            self.assertTrue(peer_aborted(d,x,{5},fault))
            (d/'admission.json').touch()
            self.assertFalse(peer_aborted(d,x,{5},fault))
    def test_rotated_tickets_and_raw_digest(self):
        with TemporaryDirectory()as d:
            e=Path(d);base=e/'成本/demo';root=e/'实验/frame'
            base.mkdir(parents=True);root.mkdir(parents=True);(e/'核验').mkdir()
            for i in range(1,7):
                f=root/f'slot{i:02d}';f.mkdir()
                save(f/'ready.json',{})
                save(f/'exit.json',dict(forced=False,code=0,exited=True,removed=True,profile_same=True,error=''))
            stream=root/'resources.jsonl'
            stream.write_text('\n'.join(json.dumps(dict(at=i/4,processes={i:1,i+1:2}))for i in (1,3,5))+'\n',encoding='utf8')
            save(root/'safety.json',dict(admissions=6,no_clients=True,save_unchanged=True,original_binaries_unchanged=True,
                 faults=[],resources=sha(stream),samples=3))
            (base/'attempts.csv').write_text('tag,safety,status\nframe,'+sha(root/'safety.json')+',completed\n',encoding='utf8')
            save(base/'summary.json',dict(table=sha(base/'attempts.csv'),admitted=6,clean_exits=6,counter={'completed':1},unsafe=[]))
            with patch('closure.envroot',return_value=e),contextlib.redirect_stdout(io.StringIO()):
                audit('demo','closed')
                q=read(e/'核验/closed.json')
                self.assertEqual(q['totals']['largest_observed_cohort'],2)
                self.assertEqual(q['sampled_peak'],{'2':1})
                self.assertEqual(q['observed_processes'],{'2':3})
                self.assertEqual(q['admissions_vs_peak'],{'6/2':1})
                stream.write_text('{}\n',encoding='utf8')
                with self.assertRaises(RuntimeError):audit('demo','tamper')
if __name__=='__main__':unittest.main()
