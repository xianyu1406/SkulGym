import unittest,copy
from batch_delivery import validate
from native_capacity_export import reconstruct
from pathlib import Path
import json
class ColdController(unittest.TestCase):
    def test_qualification(self):
        q=json.loads((Path(__file__).parent/'matched-results/native-width-express26.json').read_bytes())
        validate(q)
        for attr,x in [('inputs',777),('cold_depth',2),('scene','other'),('separation',2.),('fixed',6001)]:
            u=copy.deepcopy(q)
            for b in u['batches']:b['load'][attr]=x
            with self.assertRaises((ValueError,RuntimeError)):validate(u)
    def test_independent(self):
        p=Path(__file__).parent/'matched-results'
        base,new,allrows=[json.loads((p/('native-width-'+v+'.json')).read_bytes())for v in ('title2_26','title3_26','express26')]
        self.assertTrue({v['trial']for v in new['batches']}<={v['trial']for v in allrows['batches']})
        self.assertFalse({v['trial']for v in base['batches']}&{v['trial']for v in new['batches']})
        for x in (new,base):self.assertEqual(x['stats'],reconstruct(x['batches']))
        for k in ('6','7'):
            self.assertEqual(new['stats'][k]['frames'],base['stats'][k]['frames'])
            self.assertGreater(new['stats'][k]['cold_hz']/base['stats'][k]['cold_hz'],1.2)
if __name__=='__main__':unittest.main()
