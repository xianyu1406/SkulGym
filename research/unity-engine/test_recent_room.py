import unittest
from recent_room import evaluate
def case():
    def facts(j):return dict(free=15000,available=12100,limit=40806,system_disk=22000,storage={'E':100000,'D':15000},
                 gpu_free=8900,page_total=8837,cpu=20,at=j)
    return [dict(facts=[facts(j*16+i)for i in range(16)])for j in range(56)]
class Room(unittest.TestCase):
    def test_only_last_suffix(self):
        a=case();a[43]['facts'][0]['available']=11000
        q=evaluate(a,'E');self.assertEqual(q['max_possible'],3)
        self.assertEqual(q['overall'][3]['qualified'],55)
        a[44]['facts'][0]['available']=11878
        self.assertEqual(evaluate(a,'E')['max_possible'],2)
    def test_multiple_gates(self):
        a=case()
        for block in a:
            for r in block['facts']:r['available']=12031
        self.assertFalse(evaluate(a,'E')['tail'][3]['possible'])
        a=case();a[-1]['facts'][0]['page_total']=8900
        self.assertEqual(evaluate(a,'E')['max_possible'],0)
        with self.assertRaises(RuntimeError):evaluate(a[:-1],'E')
if __name__=='__main__':unittest.main()
