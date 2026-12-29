import unittest
import io
import itertools
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

from ranking_study import (select, assess, candidate_comparison, BODY, HEADER, OPTIONS,
                           take, parse, summarize)


def candidate(rank,first=2,pattern="0011011"):
    trials=[dict(passed=x=="1",work=10) for x in pattern]
    return dict(rank=rank,key=first,move=dict(departure=0.,aim=1.,second=-1,boost=-1,delay=0,
                  lane=0.,duration=30,x=1.),adjusted=False,stress=trials,nominal=list(trials))


def observation():
    base=dict(valid=1,action=1,key=2,work=700,cost=31.,score=90.)
    return dict(t=4,room=2,x=0.,base=base,free=dict(base,cost=10.,score=69.),order=1,
              extra_work=20,checked=True,exhaustion=False,winner=0,observed=2,
              candidates=[candidate(1.),candidate(2.,18,"1110101")])


class TestRanking(unittest.TestCase):
    def test_tie_breaks_by_prefix(self):
        self.assertEqual(select([(2.,False,True),(23.,True,True)])[0],0)
        winner,used=select([(23.,True,True),(2.,False,True)])
        self.assertEqual(winner,0)
        self.assertEqual(used,[1,0])
        self.assertEqual(select([(1.,True,True),(2.,False,False)]),(0,[0]))

    def test_heldout_never_changes_which_action(self):
        note=observation()
        original=candidate_comparison(note)
        for pattern in itertools.product(("0","1"),repeat=4):
            note["candidates"][0]=candidate(1.,2,"00"+"".join(pattern)+"1")
            result=candidate_comparison(note)
            self.assertEqual(result["index"],original["index"])
            self.assertEqual(result["used"],original["used"])

    def test_lose_a_former_success(self):
        sample=observation()
        d=assess(sample)
        self.assertTrue(d["price_move"] and d["price_total"])
        self.assertFalse(d["substantive"] or d["changed"] or d["work"])
        self.assertTrue(d["stress"]["change"] and d["stress"]["action"])
        self.assertEqual(d["stress"]["pair"],-1)
        self.assertEqual(summarize([d])["primary"]["worse"],1)
        sample["checked"]=False
        self.assertEqual(summarize([assess(sample)])["primary"]["n"],0)

    def test_invalid_key_and_no_observation(self):
        x=observation()
        x["candidates"][1]["key"]=-2
        d=candidate_comparison(x)
        self.assertTrue(d["change"])
        self.assertFalse(d["action"] or d["valid"])
        self.assertEqual(summarize([])["primary"]["stats"]["wins"],0)

    def test_lower_bound_exhaustive(self):
        values=[(x,k,l) for x in (0.,4.,21.,42.,50.)for k in (False,True)for l in (False,True)]
        for offers in itertools.product(values,repeat=3):
            best,used=select(offers)
            self.assertIn(best,used)
            self.assertLessEqual(len(used),len(offers))

    def test_malformed(self):
        with self.assertRaises(ValueError):select([])
        with self.assertRaises(ValueError):select([(float("nan"),True,True)])
        with self.assertRaises(ValueError):take(io.BytesIO(b"123"),BODY)
        with TemporaryDirectory()as folder:
            x=Path(folder)/"example.bin"
            x.write_bytes(HEADER.pack(b"SGRANK01",7,*OPTIONS,0,0,0)+struct.pack("<qq",1,0))
            self.assertEqual(list(parse(x,[])),[])
            x.write_bytes(x.read_bytes()+b"!")
            with self.assertRaises(ValueError):list(parse(x,[]))


if __name__=="__main__":
    unittest.main()
