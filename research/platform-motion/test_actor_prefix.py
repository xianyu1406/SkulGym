import unittest
from actor_prefix import follow,path_for_actor,summarize
from local_choice import FULL,MISSING,STAGES


def sample():
    event=dict(t=0,actor=1,intent=1,base=1,proposal=2,realized=True,assignment=0,prior_forecast=1,forecast=2,form="hero",threats=1)
    base=dict(incId=1,incPath=3,incMask=1)
    alternate=dict(limitedActor=2,limitedMask=2,limitedPath=10)
    return event,base,alternate


def context():
    state=[dict(room=1,version=0,fought="1",actor="1",mask="1",held="1",sampled=FULL)for _ in range(23)]
    poses={j:dict(head="hero",actorReady="1",inputLock="0",action="Move")for j in range(22)}
    key=dict.fromkeys(STAGES,MISSING);key.update(fight=1,fights=1,core=1,navCount=1,nav=1,issued=1)
    return state,poses,key


class ActorPrefix(unittest.TestCase):
    def test_same_actor_first(self):
        e,a,b=sample();self.assertEqual(path_for_actor(e,a,b),(3,"bound"))
        e.update(assignment=1,intent=2,actor=2)
        self.assertEqual(path_for_actor(e,a,b),(10,"bound"))
        e["actor"]=1;self.assertIsNone(path_for_actor(e,a,b)[0])
    def test_ambiguous(self):
        e,a,b=sample();e["prior_forecast"]=0
        self.assertEqual(path_for_actor(e,a,b),(None,"numeric"))
    def test_steps(self):
        e,a,b=sample();v=context()
        x=follow(e,3,*v);self.assertEqual((x["age"],x["chain"]),(22,22))
        v[0][2]["mask"]="2";v[0][3]["held"]="2"
        y=follow(e,3,*v)
        self.assertEqual((y["age"],y["chain"]),(22,2))
        self.assertEqual(summarize([x,y])["follow"]["3"]["same"],1)
    def test_stopped(self):
        e,_,_=sample();v=context();v[0][5]["actor"]=4
        self.assertEqual(follow(e,3,*v)["age"],5)
        v[1][3]["head"]="y"
        self.assertEqual(follow(e,3,*v)["reason"],"form")
    def test_ability(self):
        e,_,_=sample();v=context();v[0][0]["mask"]="65";v[0][1]["held"]="65"
        q=follow(e,3,*v)
        self.assertEqual(summarize([q])["follow"]["3"]["pure"],0)
        self.assertEqual(q["chain"],22)
if __name__=="__main__":unittest.main()
