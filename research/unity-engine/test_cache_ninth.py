import unittest
from pathlib import Path
from cache_ninth import edit,here
from wide_budget import numbers

class Limited(unittest.TestCase):
    def test_guard_sources(self):
        for name in ['early_warning.py','real_capacity.py','resources.py','intake_alignment.py','engine_bench.py','wide_budget.py']:
            body=(here/name).read_text('utf-8-sig')
            self.assertEqual(edit(name,body),body)
    def test_new_branch(self):
        for name in ['engine_run.py','capacity.py','wide_clients.py']:
            s=edit(name,(here/name).read_text('utf-8-sig'))
            compile(s,name,'exec')
            if name=='engine_run.py':
                self.assertIn('opt.frames==6000',s)
                self.assertIn('opt.case=="tree"',s)
                self.assertIn('opt.mode=="engine"',s)
            if name=='wide_clients.py':
                self.assertIn("v['floor']==2752",s)
                self.assertIn("cpus(s['topology'],'group',j)",s)
                self.assertIn("cache_staged8_26_report",s)
                self.assertIn("v['counts'][str(i)]>=2",s)
    def test_no_budget_on_few_starts(self):
        with self.assertRaises(RuntimeError):numbers(735.,602.,133.,3,24)
        with self.assertRaises(RuntimeError):numbers(710.,720.,0.,16,80)
