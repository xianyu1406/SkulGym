from unittest import TestCase
from dataclasses import asdict
from resources import Guard
from rotation_capacity import margins,selection,childrow
from test_protection import snapshot
class CapacityAfterRejection(TestCase):
    def sample(self,available,free,limit=2,load=10):
        return {'ceiling':limit,'readings':[{'facts':snapshot(available=available,free=free,cpu=load)}for _ in range(8)]}
    def test_minimum_vs_activation(self):
        config=asdict(Guard())
        self.assertEqual(margins(snapshot(available=8448,free=10240),config),dict(commit=0,physical=0))
        self.assertEqual(selection(self.sample(9856,11648),config,1408),2)
        self.assertEqual(selection(self.sample(9855,11648),config,1408),1)
        self.assertEqual(selection(self.sample(9856,11647),config,1408),1)
        self.assertEqual(selection(self.sample(13500,14500,1),config,1408),1)
        self.assertEqual(selection(self.sample(13500,14500,2,70),config,1408),1)
        self.assertEqual(selection(self.sample(13500,14500,0),config,1408),0)
    def test_single_bad_sample(self):
        sample=self.sample(12100,15100)
        sample['readings'][-1]['facts']['available']=9100
        self.assertEqual(selection(sample,asdict(Guard()),1408),1)
    def test_unchanged_exposure(self):
        source=['original','--case','castle','--frames','120000','--slots','2','--repeats','1']
        z=childrow(source,'resume',3,1,1)
        self.assertEqual(z,['resume_03_1p1','--case','castle','--frames','120000','--slots','1','--repeats','1'])
        self.assertEqual(source[6],'2')
