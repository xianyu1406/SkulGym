import base64
import struct
import unittest
from runtime_decisions import SIZE, compare, parse, overview, ulp, records


class NumericTests(unittest.TestCase):
    def test_fields(self):
        plan=bytearray(SIZE)
        cases=records(plan)
        self.assertEqual(cases["total"][0],65)
        self.assertEqual(cases["valid"][0],64)
        self.assertEqual(cases["upper"][0],120)
        self.assertEqual(len(plan),124)

    def test_one_unit_remains_a_mismatch(self):
        a=bytearray(SIZE)
        struct.pack_into("<f",a,65,1.)
        a[64]=1
        b=a.copy()
        b[65]+=1
        q=compare(a,b)
        self.assertFalse(q["exact"])
        self.assertTrue(q["visible"])
        self.assertEqual(q["fields"]["total"]["ulps"],1)
        b[4]=1
        self.assertFalse(compare(a,b)["chosen"])
        self.assertFalse(compare(a,b)["visible"])

    def test_order(self):
        negative=struct.pack("<f",-1.)
        adjacent=bytearray(negative)
        adjacent[0]+=1
        self.assertEqual(ulp(negative)-ulp(adjacent),1)
        self.assertEqual(ulp(struct.pack("<f",-0.)),0)
        a=bytearray(SIZE)
        b=a.copy()
        b[68]=128
        self.assertFalse(compare(a,b)["exact"])

    def test_guard(self):
        self.assertRaises(ValueError,records,b"")
        plan=bytearray(SIZE)
        plan[64]=2
        self.assertRaises(ValueError,records,plan)
        plan[64]=0
        struct.pack_into("<f",plan,65,float("nan"))
        self.assertRaises(ValueError,records,plan)

    def test_diagnostic_records_cannot_be_silently_lost(self):
        b=base64.b64encode(bytes(SIZE)).decode()
        s=("comparison\t0\t"+b+"\t"+b+"\n")*3+"origin 2 plans 1 skipped 0"
        self.assertEqual(overview(parse(s,1))["exact"],3)
        self.assertRaises(ValueError,parse,s,2)
        self.assertRaises(ValueError,parse,s.replace("comparison\t0","comparison\t1"),1)


if __name__=="__main__":
    unittest.main()
