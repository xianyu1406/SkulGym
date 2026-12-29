import unittest
from shelf_results import consider_gear,change,checkout,paid,awakening


def shelf(names,t=0,g=100):
    seen=[dict(family="equipment",available=True,price=20,unit="Gold",offer="Item|"+n)for n in names]
    seen.append(dict(family="equipment",available=True,price=0,unit="Gold",offer="Item|floor"))
    return dict(frame=t,room=1,map="x",seen=seen,gold=g,shelf=names+["floor"],chapter="a")


class Followup(unittest.TestCase):
    def test_paid_stock(self):
        old=shelf(["a","b","c"]);new=shelf(["a","b","x","y"],30,60)
        self.assertEqual(paid(old),["a","b","c"])
        q=dict(t=0,room=1,id=95,price=40,action="refresh",group="refresh",food=0,unit="Gold_inferred")
        r=checkout(q,0,[old,new],31)
        self.assertTrue(r["paired"]and r["strict"]and r["seen"])
        self.assertEqual(r["fresh"],["x","y"])
        self.assertFalse(checkout(q,0,[old,new],30)["paired"])
        new["gold"]=61
        self.assertFalse(checkout(q,0,[old,new],31)["paired"])

    def test_wrong_slot(self):
        r=dict(offer="Item|new",replacing=0)
        prior=dict(slots=["a","b"],items=["a","b"])
        after=dict(slots=["b","new"],items=["b","new"])
        self.assertTrue(consider_gear(r,prior,after)["replaced"])
        self.assertFalse(consider_gear(r,prior,after)["exact"])
        after["slots"].reverse()
        self.assertTrue(consider_gear(r,prior,after)["exact"])
        prior["slots"]=["","b"]
        self.assertFalse(consider_gear(r,prior,after)["replaced"])

    def test_repeat_upgrade(self):
        make=lambda t:dict(t=t,button=True,group="awakening",identity=True,usable=True,room=7,action="awaken test",price=30)
        before=dict(frame=0,room=7,map="demo",bones=60,skull="test",nextSkull="other")
        state=[before,dict(before,frame=15),dict(before,frame=58,bones=30),dict(before,frame=402,bones=30,skull="new")]
        jobs=awakening([make(0),make(15)],state,[s["frame"]for s in state],[dict(frame=t,chosen="act awaken test")for t in (0,15)])
        self.assertEqual(jobs["merged"],[15])
        self.assertEqual(jobs["jobs"][0]["paired"],402)
        self.assertFalse(change(before,dict(before,skull="other",nextSkull="test"),"test"))

    def test_split_when_new_prompt(self):
        before=dict(frame=0,room=7,map="x",bones=60,skull="a",nextSkull="b")
        group=dict(t=0,button=True,group="awakening",identity=True,usable=True,room=7,action="awaken a",price=30)
        data=[before,dict(before,frame=51,bones=30,skull="c")]
        out=awakening([group],data,[0,51],[dict(frame=50,chosen="act item")])
        self.assertIsNone(out["jobs"][0]["paired"])


if __name__=="__main__":unittest.main()
