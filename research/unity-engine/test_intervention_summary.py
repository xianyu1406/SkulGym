from intervention_summary import grouped
from pathlib import Path
import unittest,json

class NativePress(unittest.TestCase):
    def setUp(self):
        self.x=json.loads((Path(__file__).parent/'matched-results/branch-effects27.json').read_bytes())
    def test_all_branches(self):
        s=grouped(self.x)
        self.assertEqual((s['processes'],s['native_updates']),(28,102120))
        self.assertEqual(s,self.x['summary'])
        self.assertEqual(sum(x['not_available_last_nine']for x in s['findings'].values()),20)
        self.assertEqual(s['findings']['hero']['followup']['shifted_no_attack']['taken180'],0)
        self.assertEqual(s['findings']['hero']['followup']['shifted_no_attack']['damage180'],0)
        self.assertFalse(s['findings']['tree']['new_press_succeeded'])
    def test_tamper(self):
        self.x['examples']['hero']['arms']['release'][0]['late']['edge']=True
        with self.assertRaises(ValueError):grouped(self.x)
    def test_missing(self):
        self.x['supplement']['hero']['no_attack'].pop()
        with self.assertRaises(ValueError):grouped(self.x)
    def test_wrong_effect(self):
        self.x['examples']['tree']['effects']['60']['damage']['move']=10
        with self.assertRaises(ValueError):grouped(self.x)
