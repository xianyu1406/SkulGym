import ctypes as c
from pathlib import Path
import tempfile
import unittest
import json
from ambient_sample import Power, Value, reported, account, power_values, Worker


class CounterBoundary(unittest.TestCase):
    def test_no_cap(self):
        self.assertEqual(reported(0,0,175.3),175.3)
        self.assertEqual(reported(0,1,0.),0.)
        self.assertIsNone(reported(1,0,0.))
        self.assertIsNone(reported(0,2,0.))
        self.assertIsNone(reported(0,0,float("nan")))

    def test_unknown_power(self):
        self.assertEqual(c.sizeof(Power),12)
        self.assertEqual(c.sizeof(Value),16)
        raw=Power(255,0,255,255,0,0)
        self.assertEqual(power_values(raw),dict(ac=None,level=None,saver=None))

    def test_missing_exposure(self):
        first=dict(kind="opened",labels=["all","cpu0"],missing=[],setup=.2,setup_cpu=.18)
        seq=[dict(kind="reading",sequence=i,clock=.0005,code=0,errors=[],at=200+i,monotone=100+i,
             power=None,performance=[115,None],busy=[14,43]) for i in range(4)]
        last=dict(kind="closed",count=4,seconds=4.2,cpu=.20)
        with tempfile.TemporaryDirectory() as temp:
            f=Path(temp)/"trace"
            f.write_text("\n".join(json.dumps(z) for z in [first,*seq,last]),"utf8")
            v=account(f)
            self.assertAlmostEqual(v["steady_ms_per_second"],5)
            self.assertEqual(v["missing_values"],4)
            self.assertEqual(v["longest"],1)
            seq[-1]["at"]=201
            f.write_text("\n".join(json.dumps(z) for z in [first,*seq,last]),"utf8")
            with self.assertRaises(ValueError):
                account(f)

    def test_no_unbounded_meter(self):
        with self.assertRaises(ValueError):
            Worker("unused",[],interval=.2,limit=4)
        with self.assertRaises(ValueError):
            Worker("unused",[],interval=1,limit=10000)


if __name__=="__main__":
    unittest.main()
