from terminal_ledger import assess,split,device_rows,summarize,check_segments
import unittest
class Evidence(unittest.TestCase):
    def setUp(self):
        self.keys=[0,4096,0,0]
        self.rows=[dict(unity=8+i,tick=i,key=v,held=self.keys[i-1],binding=7+i,
            sample=262143,home=0,map=2,previous=1,ui=0,owns=0,out=1,x=0,dt=1/60)for i,v in enumerate(self.keys)]
        self.sensor=[dict(mode='mapped',row=i,unity=8+i,physical=0,request=k,held=k,pressed=k,
            sampled=262143,binding=8+i,effective=int(k>0))for i,k in enumerate(self.keys)]
    def test_exact(self):
        v=summarize(device_rows(self.rows,self.sensor,'mapped'),'mapped')
        self.assertEqual((v['device_only'],v['joined_response'],v['neutral']),(1,1,3))
        audit=[q|dict(mode='audit',effective=0)for q in self.sensor]
        g=summarize(device_rows(self.rows,audit,'audit'),'audit')
        self.assertEqual((g['observed'],g['device_only'],g['effective']),(1,1,0))
    def test_invented_edge(self):
        for k in (dict(binding=8),dict(sampled=3),dict(held=0),dict(request=0),dict(unity=10),dict(held=1),
              dict(effective=0),dict(held=1,request=1),dict(held=3,request=3)):
            z=self.sensor[:];z[1]=z[1]|k
            with self.assertRaises(ValueError):list(device_rows(self.rows,z,'mapped'))
    def test_repeated_reader(self):
        z=[self.sensor[1]|dict(row=i)for i in range(3)]
        v=summarize(device_rows(self.rows,z,'mapped'),'mapped')
        self.assertEqual((v['calls'],v['distinct_observed']),(3,1))
    def test_coverage(self):
        self.rows[-1].update(binding=6,home=1)
        y=split(self.rows);check_segments(y)
        self.assertEqual(y['unknown'],1);self.assertTrue(y['last_observation_missing'])
        self.assertEqual([j['stage']for j in y['parts']],['controlled_after','home'])
        y['parts'][0]['end']=4
        with self.assertRaises(ValueError):check_segments(y)
    def test_orthogonal(self):
        proof=dict(terminal=True,alive=True,king_event=True,committed=True,exported=True,
           reopened=True,same_file=True,king_retained=True,continued=False,wins_after=2,wins_before=2,goal_met=False)
        r=dict(ui=split(self.rows),wait=dict(advance=3,finish=1,periods=[[4,'advance',3],[4,'finish',1]]),
           device=summarize(device_rows(self.rows,self.sensor,'mapped'),'mapped'),mode='mapped',game=proof)
        self.assertTrue(assess(r)['king_handoff'])
        self.assertFalse(assess(r)['goal_met']);self.assertEqual(assess(r)['count_change'],0)
        for k in ('same_file','exported','reopened'):
            with self.assertRaises(ValueError):assess(r|dict(game=proof|{k:False}))
        for k in ('terminal','alive','king_event','king_retained','committed'):
            self.assertFalse(assess(r|dict(game=proof|{k:False}))['king_handoff'])
        self.assertIsNone(assess(r|dict(game=proof|dict(committed=False)))['goal_met'])
if __name__=='__main__':unittest.main()
