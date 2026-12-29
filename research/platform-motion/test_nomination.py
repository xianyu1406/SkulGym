import unittest
from nomination import bind

def base_case(mode):
    u=dict(id=11,slot=3,hidden=False)
    p=dict(id=18,slot=1,hidden=False)
    actors=[u,p]
    selection=p if mode=="bounded"else u
    data=dict(t=16,form="form",geometry=dict(room=4,version=1),base=0,units=actors)
    current=dict(tick=16,room=4,version=1,choice=11,choices=2,fought=1,actor=selection["id"],mask=17,sampled=262143,valid=1)
    action=dict(tick=16,mode=mode,stable="1",valid="1",room=4,version=1,baseId=11,baseSlot=3,proposedId=18,proposedSlot=1,
                actualId=selection["id"],actualSlot=selection["slot"],span=22,scale=.5,risk=2,incRisk=4,
                blocked=0,incBlocked=2,nominal=18,window=7,first=6,path=3,forecastMask=1,incMask=2,work=250,hz=1000000)
    price=dict(tick=16,room=4,valid="1",limitedStable="1",limitedActor=18,span=22,weight=.5,limitedRisk=2,limitedIncRisk=4,
         limitedNominal=18,limitedWindow=7,limitedFirst=6,limitedPath=3,limitedMask=1,limitedBlocks=0,limitedIncBlocks=2,
         limitedReason="suggest",limitedDoom="0",limitedUnpriced="0")
    return data,action,price,current,mode

class Decisions(unittest.TestCase):
    def test_control(self):
        x=bind(*base_case("control"))
        self.assertTrue(x["differs"]);self.assertFalse(x["changed"])
        self.assertEqual((x["base"],x["proposal"],x["intent"]),(11,18,11))
    def test_replacement(self):
        x=bind(*base_case("bounded"))
        self.assertTrue(x["changed"]);self.assertEqual((x["intent"],x["issued"],x["forecast"]),(18,17,1))
    def test_drift(self):
        for k in ("tick","baseSlot","actualId","proposedSlot","version","span","incRisk","forecastMask"):
            a=base_case("bounded");a[1][k]+=1
            with self.assertRaises(ValueError):bind(*a)
    def test_noninterference(self):
        a=base_case("bounded");a[3].update(fought=0,actor=0,mask=2048)
        x=bind(*a);self.assertTrue(x["changed"]);self.assertFalse(x["fought"]);self.assertEqual(x["issued"],2048)
    def test_invalid_actor(self):
        a=base_case("bounded");a[0]["units"][1]["hidden"]=True
        with self.assertRaises(ValueError):bind(*a)
    def test_veto(self):
        a=base_case("bounded");a[2]["limitedUnpriced"]="1"
        with self.assertRaises(ValueError):bind(*a)
        a=base_case("bounded");a[1]["risk"]=a[2]["limitedRisk"]=5
        with self.assertRaises(ValueError):bind(*a)
if __name__=="__main__":unittest.main()
