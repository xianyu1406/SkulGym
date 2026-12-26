import unittest,json,contextlib,io,copy
from pathlib import Path
from paired_completion import measure,audit
EXAMPLE=Path(__file__).parent/'matched-results/censored-work26.json'

class ExposureAudit(unittest.TestCase):
    def test_agreement(self):
        with contextlib.redirect_stdout(io.StringIO()):
            z=audit(EXAMPLE)
        self.assertEqual((z['cases'],z['all_match'],z['shared'],z['attempts'],z['frames']),(24,7,23,96,444445))
        self.assertAlmostEqual(z['effects']['rate'],1.0656032273387224,places=9)
        self.assertAlmostEqual(z['effects']['shared'],1.0377926890922886,places=9)
    def test_mismatch(self):
        x=json.loads(EXAMPLE.read_bytes())['blocks']
        self.assertTrue(measure(x[6])['same'])
        changed=copy.deepcopy(x[6]);changed['pairs'][0][-1]=False
        self.assertNotIn('rate',measure(changed)['effects'])
        self.assertIn('shared',measure(changed)['effects'])
        for field,alt in [('complete_checks',False),('off',False),('callbacks',0)]:
            v=copy.deepcopy(x[6]);v['runs'][0][field]=alt
            with self.assertRaises(ValueError):measure(v)
    def test_invalid_keys(self):
        x=json.loads(EXAMPLE.read_bytes())['blocks'][0]
        with self.assertRaises(ValueError):measure(dict(x,order='ABAB'))
        with self.assertRaises(ValueError):measure(dict(x,pairs=x['pairs'][:-1]))
        v=copy.deepcopy(x);v['runs'][0]['receipt']=v['runs'][1]['receipt']
        with self.assertRaises(ValueError):measure(v)

if __name__=='__main__':unittest.main()
