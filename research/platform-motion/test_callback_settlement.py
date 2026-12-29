import unittest
from target_health import check
from test_target_health import row
from test_terminal_amount import hit
from callback_settlement import settle, summary


def observe(start, maximum, end, amount, strength, new):
    first=row(0,start)
    f=list(first["enemy"][0]);f[6]=maximum;first["enemy"]=[f]
    last=row(1,end)
    g=list(last["enemy"][0]);g[6]=new;last["enemy"]=[g]
    packets=[hit(0,raw=amount,base=strength,percent=1,multiplier=1)]
    pre=check([first,last],packets)[0]
    return settle(pre,packets,[dict(current=end,maximum=new)])


class Receiver(unittest.TestCase):
    def test_limit_change(self):
        e=observe(33,33,40,50,50,90)
        self.assertTrue(e["frames"][0]["shift"])
        self.assertEqual(e["signed"]["fixed_limit"],33)
        self.assertEqual(e["signed"]["shifted"],50)
        self.assertEqual(summary([e])["above_during_shift"],1)

    def test_remaining(self):
        e=observe(25,1238,1,25,99,1238)
        self.assertTrue(e["unchanged"])
        self.assertEqual(e["signed"]["maximum_only"],99)
        self.assertEqual(e["signed"]["shifted"],25)
        self.assertFalse(e["frames"][0]["matched"])
        self.assertEqual(summary([e])["prior_unchanged_one"],1)

    def test_multiple_no_reference_replacement(self):
        packets=[hit(0,raw=7),dict(hit(1,raw=14),tick=0)]
        old=check([row(0,21),row(1,0)],packets)[0]
        e=settle(old,packets,[dict(current=14,maximum=200),dict(current=0,maximum=200)])
        self.assertEqual(e["signed"]["shifted"],21)
        self.assertEqual(e["frames"][1]["prediction"]["shifted"],7)
        self.assertEqual(summary([e])["same_sum"],2)

    def test_missing(self):
        packets=[hit(0)]
        prev=check([row(0),row(1)],packets)[0]
        q=settle(prev,packets,[dict(current=0,maximum=30)])
        self.assertIsNone(q["signed"])
        self.assertEqual(summary([q])["eligible"],0)


if __name__ == "__main__":
    unittest.main()
