import unittest
import gzip,json
from pathlib import Path
from tempfile import TemporaryDirectory
from mesh_profile import summary,meter,LABELS
from canvas_probe import emit
from lifecycle_exposure import sightings

class ComponentEvidence(unittest.TestCase):
    def test_prior_necessity(self):
        data={k:dict(ticks=1,calls=1,frequency=1000)for k in LABELS}
        r=summary([dict(observed=data,frames=50,elapsed=.05,probe=.002)])
        self.assertEqual(r['unclassified'],2)
        self.assertEqual(r['limited_match'],1)
        self.assertAlmostEqual(r['optimistic_time_fraction'],.06)
    def test_instrumentation_cannot_replace_geometry(self):
        src=meter(emit())
        self.assertIn('End(8,__state);MeshWitness.Read',src)
        self.assertEqual(src.count('MeshWitness.Read('),1)
        w=(Path(__file__).parent/'support/MeshWitness.cs.in').read_text('utf8')
        self.assertIn('PopulateUIVertex(ref current',w)
        for s in ('SetUIVertex','SetMesh(','AddVert(','__result'):
            self.assertNotIn(s,w)
    def test_sighting_requires_equipment_field(self):
        with TemporaryDirectory()as d:
            p=Path(d)/'cases.gz'
            self.assertIsNone(sightings(p))
            with gzip.open(p,'wt',encoding='utf8')as f:
                for j,(a,b) in enumerate([('Skul',''),('Skul','Ghoul_2'),('Ghoul','Arc')]):
                    f.write(json.dumps(dict(skull=a,nextSkull=b,why='see Ghoul',frame=j))+'\n')
            q=sightings(p)
            self.assertEqual(q['observations'],3)
            self.assertEqual(q['observed'],2)
            self.assertEqual(q['first']['frame'],1)
            self.assertEqual(q['last']['frame'],2)
            self.assertEqual(sum(q['skills'].values()),1)
if __name__=='__main__':unittest.main()
