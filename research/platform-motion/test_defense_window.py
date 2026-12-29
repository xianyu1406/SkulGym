import unittest
from defense_window import previous,summarize_at
from threat_stream import BITS
from cooldown_receipts import MARKS


def fixture():
    flags=sum(1<<BITS.index(k)for k in ("valid","collected","ready","projectile_channel","swap"))
    row=dict(room=1,sampled=262143,flags=flags,key=0,held=0,sequence=0,moving=0,since_dash=-1,
        cost=0.,threshold=0.,protection=0,box=[],risk=[],x0=0.,y0=0.,width=.2,height=1.)
    rows=[dict(row,t=j) for j in range(30)]
    access=[dict(t=i,flags=7,action="",after=-1,swap_cd=0.,dash_cd=0.)for i in range(len(rows))]
    event=dict(t=28,room=1,change=6.,lost_hp=4.,lost_shield=2.,attribution="linked",**{"22":dict(latest=dict(boxes=4))})
    return rows,access,event

class Timing(unittest.TestCase):
    def test_protect(self):
        r,a,e=fixture()
        r[18]["key"]=32;r[19]["held"]=32
        for x in a[19:22]:x["flags"]|=1<<MARKS.index("evading")
        q=summarize_at(e,previous(r,a,{},28))
        self.assertTrue(q["evasion_before"])
        self.assertEqual((q["evasion_lag"],q["final_evasion"]),(1,7))
    def test_cannot_use(self):
        r,a,e=fixture()
        for i in range(19,27):
            r[i]["moving"]=3;a[i].update(flags=1,dash_cd=.4)
            r[i]["box"]=[(12,0,.6,0,1,1,-.2,0,1)]
        info=summarize_at(e,previous(r,a,{},28))
        self.assertTrue(info["signals"]["active"]["n"]>0)
        self.assertFalse(info["signals"]["moving"]["dash"])
        self.assertFalse(info["signals"]["moving"]["swap"])
    def test_gap(self):
        r,a,e=fixture();r[16]["room"]=2
        self.assertEqual(len(previous(r,a,{},28)),11)
        r[20]["key"]=1;self.assertEqual(len(previous(r,a,{},28)),7)
    def test_late_key(self):
        r,a,e=fixture();r[27]["key"]=32
        q=summarize_at(e,previous(r,a,{},28))
        self.assertEqual(q["prev_dash"]["lead"],1)
        self.assertFalse(q["evasion_before"])
if __name__=="__main__":unittest.main()
