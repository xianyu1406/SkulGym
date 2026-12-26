import unittest,json
from pathlib import Path
from measured_batch import candidates,choose,Guard,reconstruct

class Capacity(unittest.TestCase):
    def setUp(self):
        self.g=Guard(instance=1152,ceiling=1056)
        self.obs=dict(free=21000,available=18500,limit=41000,cpu=10,page_total=8000,storage={'E':12000,'D':15000},gpu_free=7000,system_disk=22000)
    def rows(self,replicate=False):
        name='hero-replication26'if replicate else'hero-capacity26'
        q=json.loads((Path(__file__).parent/'matched-results'/(name+'.json')).read_bytes())
        self.assertEqual(q['stats'],reconstruct(q['batches']))
        return [dict(r,depth=1,qualified=True)for r in q['stats'].values()]
    def test_different_windows(self):
        for rep,goal,w in [(False,'single',1),(False,'throughput',7),(False,'cold',5),(True,'cold',6),(True,'throughput',8)]:
            self.assertEqual(choose(self.rows(rep),goal,8)['choice']['width'],w)
    def test_pressure(self):
        for patch in ({'cpu':56},{'free':7500},{'available':8100},{'gpu_free':1550},{'system_disk':12287},
                      {'storage':{'E':6500,'D':15000},'cpu':70}):
            with self.subTest(patch=patch):
                rows=candidates(self.rows(),self.g,[dict(self.obs,**patch)]*8,2752,222,'E')
                self.assertIsNone(choose(rows,'throughput',8))
    def test_width(self):
        obs=dict(self.obs,available=4352+2752+3*1152)
        values=candidates(self.rows(),self.g,[obs]*8,2752,222,'E')
        self.assertEqual(choose(values,'throughput',8)['choice']['width'],3)
        values=candidates(self.rows(),self.g,[obs]*7+[dict(obs,page_total=8020)],2752,222,'E')
        self.assertIsNone(choose(values,'throughput',8))
