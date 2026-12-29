import unittest
from retail_observation import epochs,family,seen,evaluate,funds,consequence


def sample(t,price=40):
    raw=dict(objectNames=["CollectorReroll/shop"],objectIds=[1],objects=[1.,1.,1.,1.,1.,0.],prices=[price],currency=[""],stock=[""])
    return dict(frame=t,room=1,chapter="entry",stage=1,map="demo",gold=100,shelf=["a","b","c","d"],seen=seen(raw))


def record():
    return dict(price=40,unit="Gold_inferred",usable=True,button=True,identity=True,group="refresh",action="refresh")


class MarketTest(unittest.TestCase):
    def test_intervals(self):
        z=[sample(1),sample(31),sample(62),sample(66,50)]
        rows=epochs(z)
        self.assertEqual([r["frames"]for r in rows],[3,1])
        self.assertEqual([r["usable"]for r in rows],[3,1])
        z[1]["seen"]=[]
        self.assertEqual(len(epochs(z)),3)

    def test_renamed(self):
        self.assertEqual(family("DroppedGear","Gold","Item|x",10),"equipment")
        self.assertIsNone(family("DroppedGear","Gold","Item|x",0))
        self.assertEqual(family("DroppedGear","DarkQuartz","Item|x",100),"permanent_offer")
        self.assertEqual(family("PurchasableCurrency","Gold","Wallet|Bone|10",200),"materials")

    def test_paired(self):
        rows=[sample(5),sample(21),sample(40)]
        rows[1]["gold"]=60
        rows[2].update(gold=60,shelf=["e","f","g","h"])
        q=record()
        evaluate(q,rows[0],rows,1,41)
        self.assertTrue(q["verified"])
        self.assertEqual((q["debit"],q["effect"],q["both"]),(16,35,35))
        short=record()
        evaluate(short,rows[0],rows,1,40)
        self.assertFalse(short["verified"])
        self.assertEqual(short["debit"],16)

    def test_no_credit(self):
        a=record();a["identity"]=False
        before=sample(2);after=sample(3)
        after.update(gold=60,shelf=["z","d","e","c"])
        evaluate(a,before,[after],0,46)
        self.assertFalse(a["verified"])
        r=record();after["room"]=2
        evaluate(r,before,[after],0,46)
        self.assertFalse(r["verified"])

    def test_wallet(self):
        coins=dict(gold=90,foodReserve=50)
        q=dict(currency="",kind="CollectorReroll",price=60)
        self.assertEqual(funds(coins,q),("Gold_inferred",90,True,False))
        drop=dict(action="resource Bone 20",group="materials")
        self.assertFalse(consequence({"bones":3},{"bones":22},drop))
        self.assertTrue(consequence({"bones":3},{"bones":23},drop))

    def test_change_alone_not_upgraded(self):
        s={"skull":"a","nextSkull":"b"}
        name=dict(action="awaken a",group="awakening")
        self.assertFalse(consequence(s,{"skull":"b","nextSkull":"a"},name))
        self.assertTrue(consequence(s,{"skull":"a2","nextSkull":"b"},name))


if __name__=="__main__":unittest.main()
