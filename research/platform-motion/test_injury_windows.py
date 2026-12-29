import unittest
from injury_windows import effects,coverage,summary,run

def case():
    sequence=[dict(taken=0,room=4,version=8,hp=8)for i in range(11)]
    end=dict(frame=11,taken=8,hp=0,room=5)
    initial=dict(t=6,room=4,version=8,age=4,visible=4,threats=1,actual=[3],calibrated=[3],default=[],spatial=[3])
    return sequence,end,{6:initial},{6:"observed"}


class Injuries(unittest.TestCase):
    def test_last_not_dropped(self):
        a=case();r=run(*a)
        x,=r["events"]
        self.assertTrue(x["terminal"]and x["death"])
        self.assertEqual(x["6"]["outcome"],"lost_body")
        self.assertEqual(summary([x])["22"]["indication"],1)
    def test_never_look_forward(self):
        a=case();a[2][6].update(visible=5,age=5,actual=[6],spatial=[3,6])
        x,=run(*a)["events"]
        self.assertEqual(x["6"]["outcome"],"wrong_time")
        self.assertTrue(x["6"]["calibrated"])
    def test_lead(self):
        a=case();v=a[2].pop(6);v.update(visible=2,age=2,t=9,actual=[2],spatial=[2]);a[2][9]=v
        x,=run(*a)["events"]
        self.assertEqual(x["6"]["outcome"],"timed");self.assertEqual(x["early"]["outcome"],"no_sample")
    def test_unseen(self):
        a=case();a[2].clear();a[3][6]="dashing"
        x,=run(*a)["events"]
        self.assertEqual(x["22"]["latest"],"dashing")
    def test_accounting(self):
        a=case();a[0][4]["taken"]=3;a[0][5]["taken"]=5
        res=run(*a)
        self.assertEqual(len(res["reset"]),1);self.assertEqual(res["net"],8)
        self.assertEqual(summary(res["events"])["episodes_of_increase"],2)
    def test_cutoff(self):
        e=dict(t=24,room=4,version=8);v=case()[2][6];v.update(t=2,age=22)
        self.assertEqual(coverage(e,{2:v},{},22)["count"],1)
        e["t"]=25;self.assertEqual(coverage(e,{2:v},{},22)["count"],0)
if __name__=="__main__":unittest.main()
