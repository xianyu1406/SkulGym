import unittest
from joint_followup import trajectory,follow,choose,labels,summarize
from air_handover import FULL


def fixture():
    states=[dict(room=7,mask=0,held=0,sampled=FULL,hp=18,taken=4,valid=1,fought=1,actor=-23) for i in range(30)]
    coords={i:dict(room=7,x=0.,y=0.,ground=1,floor=1,width=.25,ceiling=0,wall=0) for i in range(30)}
    return [states,{},coords,2,22,{-23,-12},{"control":-23,"other":-12}]


class Follow(unittest.TestCase):
    def test_complete(self):
        q=fixture();v=follow(*q)
        self.assertEqual((v["age"],v["status"]),(22,"complete"))
        self.assertTrue(v["no_motion_no_damage"])
        q[1][2]=[(-23,1),(-12,4)]
        q[1][23]=[(-12,6)];q[1][24]=[(-23,12)]
        v=follow(*q)
        self.assertFalse(v["no_motion_no_damage"]);self.assertEqual(v["output"],11)
        self.assertEqual((v["first"],v["victims"]),(1,[-23,-12]))
    def test_other_source(self):
        q=fixture();q[1][5]=[(11,5)];q[1][6]=[(-12,7)];q[0][9]["actor"]=-12
        v=follow(*q);self.assertEqual((v["first_any"],v["first"],v["other_focus"]),(4,5,7))
        self.assertIsNone(v["first_by"]["control"])
    def test_coverage(self):
        q=fixture();q[2].pop(11);v=follow(*q)
        self.assertEqual(v["movement"]["missing"],1);self.assertFalse(v["no_motion_no_damage"])
        q[0][7]["held"]=16;q[1][6]=[(-23,1)];v=follow(*q)
        self.assertEqual((v["age"],v["status"],v["output"]),(4,"unconfirmed",0))
        q[0][7]["room"]=8;self.assertEqual(follow(*q)["status"],"transition")
    def test_counters(self):
        q=fixture()
        for x in (3,4,5,8,9):
            q[2][x]["ground"]=0;q[2][x]["ceiling"]=1
        q[2][4]["x"]=1;q[2][7]["x"]=1;q[2][9]["x"]=1
        z=trajectory(q[2],7,2,24)
        self.assertTrue(z["returned"]);self.assertEqual(z["ceiling_starts"],2);self.assertEqual(z["reversals"],5)
    def test_selection(self):
        x=[dict(t=t,ok=t%3==0)for t in range(116)]
        self.assertEqual([s["t"]for s in choose(x,22,lambda z:z["ok"])],[0,24,48,72,96])
    def test_complete_labels_match_summary(self):
        args=fixture()
        args[1][5]=[(-7,20),(-23,7)]
        snap=dict(chosen="-23",selected="-23",attackId="-12",noPriorId="-23",noHistoryId="-12")
        candidates=[dict(id=j,gapX="1",gapY="0",hidden="0")for j in ("-23","-12")]
        args[-1]=actors=labels(candidates,snap)
        row=dict(role="same",first_key="both",actors=actors)
        row["22"]=follow(*args)
        summary=summarize([row],"22")
        self.assertEqual(summary["unique_first"],1)
        self.assertEqual(summary["no_history"]["correct"],0)
        self.assertEqual(summary["incumbent"]["correct"],1)
        self.assertEqual(summary["no_history"]["observed"],0)
        empty=summarize([],"120")
        self.assertEqual(empty["unique_first"],0)
    def test_distance(self):
        sample=dict(chosen="2",selected="2",attackId="2",noPriorId="1",noHistoryId="2")
        opts=[dict(id=j,gapX="1",gapY="0",hidden="0")for j in ("1","2")]
        self.assertEqual(labels(opts,sample)["distance"],2)
        opts[1]["hidden"]="1";self.assertEqual(labels(opts,sample)["distance"],1)
if __name__=="__main__":unittest.main()
