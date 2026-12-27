import unittest,io,tempfile,json,contextlib
from pathlib import Path
from pilot.autoplay import finish_native
class UI:
    def __init__(self,at=4):
        self.times=0;self.at=at
    def call(self,op,frames):
        assert (op,frames)==('settle',600)
        self.times+=1
        home=self.times==self.at
        return dict(home=home,scene='Castle'if home else 'Chapter5',presses=self.times,
            terminal=dict(controls=599*self.times,queries=0,committed=0,physical=0,virtualOnly=0,firstVirtual=-1,firstMask=0))

class Return(unittest.TestCase):
    def setUp(self):
        self.root=tempfile.TemporaryDirectory();self.addCleanup(self.root.cleanup)
        self.dir=Path(self.root.name)/'play';self.dir.mkdir()
        out=contextlib.redirect_stdout(io.StringIO());out.__enter__();self.addCleanup(out.__exit__,None,None,None)
    def records(self):
        return [json.loads(l)for l in (self.dir/'settlement.jsonl').read_text('utf8').splitlines()]
    def test_late(self):
        result=finish_native(UI(51),self.dir)
        self.assertEqual(result['batches'],51)
        rows=self.records();self.assertEqual(len(rows),51)
        self.assertFalse(any(r['home']for r in rows[:50]));self.assertTrue(rows[-1]['home'])
        self.assertEqual(result['controls'],51*599)
    def test_never(self):
        with self.assertRaises(RuntimeError):finish_native(UI(9),self.dir,max_batches=6)
        self.assertEqual(len(self.records()),6)
    def test_diagnostic_failure(self):
        game=UI()
        class Invalid:
            def call(self,*a,**k):
                r=game.call(*a,**k);r['terminal']['queries']=-1;return r
        with self.assertRaises(RuntimeError):finish_native(Invalid(),self.dir)
        self.assertEqual(self.records()[0]['terminal']['queries'],-1)
    def test_budget(self):
        g=UI()
        with self.assertRaises(RuntimeError):finish_native(g,self.dir,max_seconds=0)
        self.assertEqual(g.times,0)
    def test_stop(self):
        g=UI();(self.dir.parent/'STOP').touch()
        with self.assertRaises(RuntimeError):finish_native(g,self.dir)
        self.assertEqual(g.times,0)
if __name__=='__main__':unittest.main()
