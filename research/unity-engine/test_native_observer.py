"""Simulated sensor absences must not excuse loss of native binding."""
from unittest import TestCase
from native_input_audit import alignment,COLUMNS,FULL
from decision_pass import lag,expose
import numpy as np

class Presence(TestCase):
    def witness(self):
        x=np.zeros((4,len(COLUMNS)),dtype='i4')
        x[:,0]=np.arange(4)
        x[:,1]=np.arange(20,24);x[:,2]=np.arange(21,25)
        x[:,3]=[1,4096,0,2];x[:,4]=[1,1,0,0];x[:,5]=[1,0,0,1];x[:,6]=x[:,1]
        x[:,7]=FULL;x[:,8]=x[:,3];x[:,9]=x[:,3];x[:,10]=[0,1,4096,0]
        x[:,11]=[0,1,0,0];x[:,12]=[0,1,0,0];x[:,13]=[FULL,FULL,0,0]
        return x,dict(held=2,sampled=FULL,pressed=2)
    def test_missing_projection_only(self):
        r=alignment(*self.witness())
        self.assertEqual((r['sensor_missing'],r['inferred_wrong_without_sensor']),(2,1))
        self.assertEqual(r['native_missing']+r['wrong_direct']+r['telemetry_mismatch'],0)
        self.assertEqual(r['intervals'][0]['nonzero_confirmed'],1)
    def test_proof_required(self):
        x,end=self.witness();x[1,7]=0
        r=alignment(x,end);self.assertEqual(r['native_missing'],1)
        self.assertEqual(r['intervals'][0]['nonzero_confirmed'],0)
        x,end=self.witness();x[1,8]=0
        self.assertEqual(alignment(x,end)['wrong_direct'],1)
    def test_unexpected_disagreement(self):
        x,end=self.witness();end['held']=0;x[0,2]+=1;x[1,4]=0
        r=alignment(x,end);self.assertEqual(r['skipped_updates'],1)
        self.assertEqual(r['prior_mismatch'],1);self.assertEqual(r['telemetry_mismatch'],1)
        x[0,0]=1
        with self.assertRaises(RuntimeError):alignment(x,end)
    def test_time_and_observation_filters(self):
        self.assertEqual(lag(np.array([6,3,0]),7).tolist(),[3,0,7])
        masks=expose(np.array([0,1,9,11,4,8,10,64,32]))
        self.assertEqual([int(masks[k].sum())for k in ('ready','encounter','fighting','dialogue','blocked')],[3,2,1,1,1])
