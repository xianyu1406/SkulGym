import unittest
from online_contacts import measure,STEP,FULL,summary,predict,performance


def fixture():
    events={}
    states=[dict(mask=64 if i in (0,3,22,44,66)else 0,valid=1,actor=-7,fought=1,room=1,ground=1,choices=2,
                 sampled=FULL,held=0)for i in range(90)]
    for t in range(1,len(states)):states[t]["held"]=states[t-1]["mask"]
    return states,events,{i:"a"for i in range(90)},{i:1 for i in range(90)}


class Prequential(unittest.TestCase):
    def test_overlap_and_bounds(self):
        q=fixture();q[1][21]=[(-7,4.)];q[1][22]=[(-9,1.),(-7,3.)]
        r=measure(*q);a,b,c=r["opportunities"]
        self.assertEqual(r["counts"],dict(overlap=1,ambiguous=1,complete=3))
        self.assertEqual((a["label"],a["trials"],b["trials"],c["trials"]),(1,0,1,2))
        self.assertEqual((b["forecast"]["trial"],b["forecast"]["form"]),(.5,2/3))
    def test_past_only(self):
        q=fixture();before=measure(*q)["opportunities"]
        q[1][22]=[(-7,12.)]
        after=measure(*q)["opportunities"]
        self.assertEqual(before[1]["forecast"],after[1]["forecast"])
        self.assertEqual(after[1]["context"][2],0)
        self.assertEqual(after[2]["context"][2],1)
        self.assertNotEqual(before[2]["forecast"],after[2]["forecast"])
    def test_missing(self):
        q=fixture();q[2].pop(11);q[0][23]["held"]=0;q[2][58]="b"
        a=measure(*q)
        self.assertEqual(a["counts"],dict(overlap=1,missing_head=1,readback=1,form_changed=1,complete=1))
        self.assertEqual(a["opportunities"][0]["trials"],0)
    def test_identity(self):
        q=fixture();q[1][0]=[(-4,1.)];q[1][2]=[(-7,1.)]
        a=measure(*q)["opportunities"];self.assertEqual((a[0]["target"],a[0]["label"]),(1,0))
        self.assertEqual(summary(a)["all"]["brier"]["flat"],.25)
    def test_changed_form(self):
        q=fixture();q[1][5]=[(-7,4)]
        for j in range(23,90):q[2][j]="b"
        a=measure(*q)["opportunities"]
        self.assertEqual((a[1]["form"],a[1]["trials"],a[1]["forecast"]["pooled"]),("b",0,2/3))
    def test_null(self):
        self.assertEqual(performance([]),{"n":0})
        self.assertEqual(predict([],[],[0,1,0,0])["trial"],0)
if __name__=="__main__":unittest.main()
