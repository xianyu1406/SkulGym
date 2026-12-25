import unittest,tempfile
from pathlib import Path
from exception_context import classify,scan
from loop_budget import phases

class Incident(unittest.TestCase):
    def test_header_and_order(self):
        lines=['[Load Stage] Chapter2, stage 1','System.ArgumentOutOfRangeException: index',
          'Parameter name: index','  at System.ThrowHelper.Throw ()',
          '  at Characters.Manager.Update ()','[Load Stage] Chapter3, stage 0',
          'NullReferenceException','  at Level.Chest.OnDiscard ()','  at Characters.Gear.Items.Item.OnDestroy ()']
        _,events=scan(lines)
        a,b=classify(lines,events)
        self.assertEqual((a['original'],a['observed_owner']),('unknown','Characters.Manager.Update'))
        self.assertEqual(a['next_stage'],(6,'Chapter3'))
        self.assertTrue(b['follows_item_destruction'])
        self.assertIsNone(b['next_stage'])
    def test_reject_missing_stages(self):
        with tempfile.TemporaryDirectory()as temp:
            f=Path(temp)/'trace.tsv'
            text='stage\tcalls\tticks\tmax\tfrequency\tintact\n'
            text+=''.join(f't{i}\t9\t1000\t200\t1000000\tTrue\n'for i in range(116))
            f.write_text(text,encoding='utf8')
            q=phases(f,10,1000000)
            self.assertEqual(q['readings']['t7']['per_control_us'],100.)
            for other in (text.replace('\nt9\t','\nt8\t',1),text.replace('True','False',1)):
                f.write_text(other,encoding='utf8')
                with self.assertRaises(RuntimeError):phases(f,10,1000000)
if __name__=='__main__':unittest.main()
