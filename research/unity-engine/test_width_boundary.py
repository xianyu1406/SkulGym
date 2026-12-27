from width_boundary import ORDER,assess
import unittest
def inputs(fast):
    out=[]
    for i,n in enumerate(ORDER):
        speed=100 if n==7 else fast[i//2]
        out.append(dict(id=i,width=n,frames=n*120,physics=n*120,callbacks=n*120,per_actor=120,
          active=n*120/speed,inclusive=n*240/speed,active_hz=speed,cold_hz=speed/2,
          cpu_per10k=5,p99=20,peak=40,simultaneous=n*40,overlap=.9,eligible=True))
    return out
class Crossover(unittest.TestCase):
    def test_tolerance(self):
        self.assertEqual(assess(inputs([102]*4))['choice']['active_hz']['width'],7)
        self.assertEqual(assess(inputs([108]*4))['choice']['cold_hz']['width'],8)
        self.assertEqual(assess(inputs([93]*4))['choice']['active_hz']['width'],7)
    def test_order(self):
        choice=assess(inputs([152,98,98,150]))['choice']['active_hz']
        self.assertIsNone(choice['width']);self.assertFalse(choice['same_direction'])
    def test_normalization(self):
        v=inputs([100]*4)
        self.assertEqual(assess(v)['choice']['active_hz']['marginal_efficiency'],.875)
        for d in (dict(active=4),dict(id=0),dict(width=7),dict(callbacks=960-1),dict(eligible=False)):
            w=v.copy();w[1]=w[1]|d
            with self.assertRaises(ValueError):assess(w)
if __name__=='__main__':unittest.main()
