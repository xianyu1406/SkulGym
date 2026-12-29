import unittest
from joint_evidence import edges,distribution

def row(t):
    return dict(tick=str(t),room="0",form="a",final="64"if t==0 else "0",actor="11",held="64"if t==1 else"0",
        valid="1",armed="1" if t==0 else "0",trials="0" if t<22 else "1",landed="0" if t<22 else "1")

def shadow():
    credit=dict(start="0",settled="22",room="0",form="a",actor="11",issued="64",first="2",victim="11",before="0",hits="0",
        valid="1",landed="1",confirmed="1",ambiguous="0",reason="complete")
    return [row(i)for i in range(23)],[credit],[dict(tick="2",victim="11",amount="2.2")]

class VerifyReceipts(unittest.TestCase):
    def test_actual(self):
        a,b,c=shadow()
        self.assertEqual(edges(a,b,c)["recent"],{"a":[1,1]})
        b[0]["landed"]="0"
        with self.assertRaises(ValueError):edges(a,b,c)
    def test_future(self):
        a,b,c=shadow();a[21]["trials"]="1"
        with self.assertRaises(ValueError):edges(a,b,c)
    def test_wrong_person(self):
        a,b,c=shadow();c[0]["victim"]="90"
        with self.assertRaises(ValueError):edges(a,b,c)
        b[0]["landed"]="0";b[0]["victim"]="90";a[22]["landed"]="0"
        self.assertEqual(edges(a,b,c)["recent"]["a"],[0,1])
    def test_readback(self):
        a,b,c=shadow();a[1]["held"]="0"
        with self.assertRaises(ValueError):edges(a,b,c)
        b[0].update(first="-1",victim="0",reason="input",settled="1",landed="0",confirmed="0",valid="0")
        a[22].update(trials="0",landed="0")
        self.assertEqual(edges(a,b,c)["recent"],{})
    def test_multiple(self):
        a,b,c=shadow();c.append(dict(tick="2",victim="7",amount="1"))
        with self.assertRaises(ValueError):edges(a,b,c)
        b[0].update(reason="multiple",ambiguous="1",valid="0",landed="0")
        a[22].update(trials="0",landed="0")
        self.assertEqual(edges(a,b,c)["why"],{"multiple":1})
    def test_end(self):
        a,b,c=shadow();a=a[:18];b[0].update(settled="18",reason="end",valid="0",landed="0")
        self.assertEqual(edges(a,b,c)["recent"],{})
    def test_record(self):
        a,b,c=shadow()
        for wrong in [[],b+b]:
            with self.assertRaises(ValueError):edges(a,wrong,c)
    def test_time(self):
        self.assertEqual(distribution(list(range(1,101)))["p95"],95)

if __name__=="__main__":unittest.main()
