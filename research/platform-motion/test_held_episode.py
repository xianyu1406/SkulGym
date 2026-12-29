import unittest
from held_episode import describe,totals,ranges
from air_handover import FULL


def example():
    keys=[0]+[2048]*75+[0]*7+[2048]+[0]*150
    states=[dict(tick=i,room="1",mask=v,held=keys[i-1],sampled=FULL,bones="0"if i<82 else "3",gold=0,hp=1,
       shield=0,quartz=0,items=0,objects=1,dialogue="1"if i==78 else "0",focus=44 if i<69 else 55,name="Test",mode="Pressing")
       for i,v in enumerate(keys)]
    world={1:{44},74:{55},83:{55}}
    presses=[dict(t=1,focus=44,room=1),dict(t=83,focus=55,room=1)]
    receipts=dict(links=[dict(t=k["t"],object=k["focus"],room=1,horizon=60,status="not_observed")for k in presses],
              objects=[dict(t=72,active=True,room=1,object=44,method="hold"),dict(t=83,active=True,room=1,object=44,method="late")])
    return states,keys,world,presses,receipts


class WholeAction(unittest.TestCase):
    def test_combine(self):
        self.assertEqual(list(ranges([0,2049,2048,0,2048])),[(1,3),(4,5)])
        self.assertEqual(list(ranges([])),[])
    def test_episodes(self):
        a,b=describe(*example())
        self.assertEqual(a["late_calls"],[[72,"hold"]])
        self.assertEqual((a["channel"],a["pressed"],a["release"],a["stop"]),("hold",75,True,83))
        self.assertEqual(a["net"],{"bones":3})
        self.assertEqual(a["changed_while_held"],69)
        self.assertEqual(a["inventory"]["first_missing"],74)
        self.assertEqual(a["dialogue"],78)
        self.assertEqual(b["channel"],"tap")
        self.assertFalse(b["calls"])
        self.assertEqual(totals([a,b])["late"],1)
    def test_no_sensor(self):
        x=example();u,_=describe(*x[:4]);self.assertEqual(u["original"],"unmeasured")
        self.assertFalse(u["late_calls"])
    def test_truncation(self):
        x=example()
        for i in range(68,83):x[0][i]["room"]=2
        u,_=describe(*x)
        self.assertEqual((u["bound"],u["entire"],u["release"],u["inventory"]["first_missing"]),("room",False,None,None))
        self.assertFalse(u["net"]or u["calls"])
    def test_unknown(self):
        x=example()
        x[0][10]["sampled"]=0;x[0][77]["held"]=1
        x[2].clear()
        u,_=describe(*x)
        self.assertEqual(u["reads_missing"],[9])
        self.assertFalse(u["release"]or u["entire"])
        self.assertIsNone(u["inventory"]["first_missing"])
    def test_orphan(self):
        x=example();x[3].pop()
        with self.assertRaises(ValueError):describe(*x)
if __name__=="__main__":unittest.main()
