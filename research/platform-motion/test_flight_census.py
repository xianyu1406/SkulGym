import unittest

from flight_census import fields, statistics, consequence, prefix
from test_observed_flight import entry


def point(i,**values):
    return dict(dict(t=i,key=2,held=2,meta=(1<<9)+1,sampled=262143,form="control",player=6,
         room=5,version=7,epoch=1,taken=1.,dmg=2.,floor=-1,roof=False,body_live=True,evade=False),**values)


class CensusTest(unittest.TestCase):
    def test_control_rights(self):
        r=dict(tick=0,version=7,stateRoom=5,room=5,held=2,mask=2,source=0,target=2,to=3,planStage=4,
               requested=1,battleActor=11,head="control",fought=1)
        self.assertTrue(fields(point(0),r)["eligible"])
        for bit in (1,2,3,4,7):
            f=point(0);f["meta"]|=1<<bit
            self.assertFalse(fields(f,r)["eligible"])
        for bit in (0,9):
            f=point(0);f["meta"]&=~(1<<bit)
            self.assertFalse(fields(f,r)["eligible"])
        with self.assertRaisesRegex(ValueError,"controller"):fields(point(0,key=0),r)

    def test_bounds_observed_per_position(self):
        d=[None,entry(1),entry(2,stage=0),entry(3,stage=4,actor=8),entry(4,stage=4)]
        self.assertEqual(prefix(d),[dict(begin=1,n=2,stage=3),dict(begin=4,n=1,stage=4)])

    def test_incident_censoring(self):
        end=point(2,held=1,meta=515,floor=2,taken=8,dmg=15)
        f=[point(0),point(1,key=1,roof=True,taken=3),end]
        r=consequence(f,0)
        self.assertEqual((r["stop"],r["damage"],r["ceiling"],r["reversals"],r["floor"]),("contact",7,1,1,2))
        for field in ("room","epoch","player","form","version"):
            got=consequence(f[:2]+[dict(end,**{field:99})],0)
            self.assertEqual((got["stop"],got["damage"],got["age"]),("identity",2,1))
        self.assertEqual(consequence(f[:2]+[dict(end,held=2)],0)["stop"],"readback")
        self.assertEqual(consequence(f,0,1)["stop"],"timeout")

    def test_percentile(self):
        self.assertEqual(statistics([],1),{"n":0})
        self.assertEqual(statistics([1,19,100,101],1000000),
               dict(n=4,mean=55.25,p50=19.,p95=101.,p99=101.,p100=101.))


if __name__=="__main__":
    unittest.main()
