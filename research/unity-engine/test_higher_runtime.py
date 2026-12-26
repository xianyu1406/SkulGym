"""Validate host-extension constraints without starting clients or writing game files."""
from pathlib import Path
import unittest,ast
from higher_runtime import translate
from engine_run import Guard

class Extension(unittest.TestCase):
    def test_four_targets_only(self):
        here=Path(__file__).parent
        for k in ('engine_run.py','capacity.py','prepare_lab.py','wide_clients.py','resources.py','early_warning.py','intake_alignment.py','wide_budget.py'):
            original=(here/k).read_text(encoding='utf-8-sig');v=translate(k,original);ast.parse(v)
            if k in ('engine_run.py','capacity.py','prepare_lab.py','wide_clients.py'):self.assertNotEqual(v,original)
            else:self.assertEqual(v,original)
    def test_limits(self):
        here=Path(__file__).parent
        for name in ('engine_run.py','wide_clients.py'):
            text=translate(name,(here/name).read_text(encoding='utf-8-sig'))
            if name.startswith('engine'):
                self.assertIn('opt.mode=="engine"',text)
                self.assertIn('opt.frames==6000',text)
                self.assertIn('opt.build=="pureclock26"',text)
                self.assertIn('opt.slots<=9',text)
            else:
                self.assertIn('phase_eight26_report',text)
                self.assertIn("q['slots']==8",text)
                self.assertIn("q['metrics']['groups']>=2",text)
    def test_preflight_nine(self):
        here=Path(__file__).parent;name='capacity.py'
        s=translate(name,(here/name).read_text(encoding='utf8'))
        body=next(n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef)and n.name=='ceiling')
        ns={};exec(compile(ast.Module(body=[body],type_ignores=[]),name,'exec'),ns)
        row=dict(free=26000,available=30000,storage={'D':22000,'E':32000},limit=41000,
           gpu_free=9900,page_total=8000,cpu=20,system_disk=23000)
        f=ns['ceiling'];g=Guard()
        self.assertEqual(f(g,row,9)['max_safe'],9)
        self.assertIn('physical',f(g,dict(row,free=24575),9)['by_slots'][9])
        self.assertIn('logging',f(g,row,9,3400,'E')['by_slots'][9])
        self.assertIn('commit',f(g,dict(row,available=22783),9)['by_slots'][9])
        with self.assertRaises(ValueError):f(g,row,10)
        with self.assertRaises(RuntimeError):translate('capacity.py','unexpected version of capacity')

if __name__=='__main__':unittest.main()
