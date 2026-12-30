import io
import unittest

from suffix_review import flag,validate_choice,timeline


def make(key=2,n=2,cost=8):
    x=dict(key=key,age=n,deck=5,jump=-1,dash=-1,kind=2,aim=2.,score=cost,x=4.)
    x["path"]=[(key,4.,1.)]*n
    return x


def offer(p):
    return dict(selected=p,trajectory=p["path"]if p else [],summary=dict(used=30,elapsed=3))


def state(key=2):
    return dict(state=dict(t=1,current=key,known=True,x=4.,y=1.),
        alternatives={0:offer(make()),1:offer(make(key,cost=9))},
        aim=3.,target=2.,held=2)


def prior():
    return [dict(actual=2,chosen=make(n=3,cost=10),aim=3.,target=2.)]


def checked():
    p=make()
    return dict(lookup=True,guard=False,kept=True,new=0,tried=True,us=2.,reasons=[],air=2,ground=3,
        review=dict(age=2,key=2,deck=5),suffix=p,chosen=p)


class TestObservedSuffix(unittest.TestCase):
    def test_tie_retains(self):
        x=validate_choice("tape",prior(),state(),checked())
        self.assertEqual((x["deviation"],x["remaining"],x["cost"],x["elapsed"]),(0,9,35,5))
        q=checked();q["kept"]=False
        with self.assertRaisesRegex(ValueError,"arbitration"):
            validate_choice("tape",prior(),state(),q)

    def test_reuse_requires_no_search(self):
        q=checked();q.update(lookup=False,new=-1)
        self.assertEqual(validate_choice("reuse",prior(),state(),q)["cost"],5)
        with self.assertRaisesRegex(ValueError,"arbitration"):
            validate_choice("feedback",prior(),state(),q)

    def test_feedback_can_adjust_arrival_only(self):
        q=checked();q["chosen"]=q["suffix"]=make(n=3)
        validate_choice("feedback",prior(),state(),q)
        with self.assertRaisesRegex(ValueError,"remaining actions"):
            validate_choice("tape",prior(),state(),q)
        q["chosen"]["jump"]=1
        with self.assertRaisesRegex(ValueError,"absolute ability"):
            validate_choice("feedback",prior(),state(),q)

    def test_bad_readback_and_target_change(self):
        for field,v,reason in (("held",1,"application"),("target",8.,"objective")):
            x=state();x[field]=v
            with self.assertRaisesRegex(ValueError,reason):
                validate_choice("feedback",prior(),x,checked())

    def test_two_charges_when_alternative_verified(self):
        q=checked();q.update(guard=True,new=1)
        x=validate_choice("feedback",prior(),state(1),q)
        self.assertEqual((x["actual"],x["chosen"]["key"],x["cost"]),(1,2,65))

    def test_no_observation_beyond_difference(self):
        q=checked();q.update(tried=False,reasons=[],air=0,ground=0,suffix=None,
                             kept=False,guard=True,us=0,review=None)
        a=state(1);a["alternatives"][1]=offer(None)
        a.update(following=False,results={"feedback":q})
        b=dict(following=True,results={"feedback":None})
        window=dict(begin=1,n=2,stop="window")
        v=timeline({1:a,2:b},window,"feedback")
        self.assertEqual((v["stop"],v["common"],len(v["log"])),("different",0,1))
        b["results"]["feedback"]=checked()
        with self.assertRaisesRegex(ValueError,"censoring"):
            timeline({1:a,2:b},window,"feedback")

    def test_bad_flag(self):
        with self.assertRaisesRegex(ValueError,"flag"):flag(io.BytesIO(b"\x02"))


if __name__=="__main__":
    unittest.main()
