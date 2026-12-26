"""Prospective design checks using only synthetic masks."""
import unittest
from collections import Counter
from reserve_probe import sequence,check_design,modify,LEVELS
class Conflict(unittest.TestCase):
    def test_mirror(self):
        self.assertEqual(sequence(1,False),[(0,'original')]*2)
        for n in range(1,7):
            x=sequence(n,True)
            self.assertEqual(x,x[::-1]);self.assertEqual(len(x),2+6*n)
            self.assertEqual(set(Counter(x).values()),{2})
            self.assertEqual({k for j,k in x},set(LEVELS))
            self.assertEqual([j for j,k in x if k=='original'],[0,0])
    def test_offsets(self):
        seq=[2]*280;seq[14]=34;seq[34]=33
        sample=[dict(unlocked=False,cooldown=.5)]
        rows=[dict(aim=30,next=30,debit=2,sample=sample),dict(aim=40,next=87,debit=3,sample=sample),
              dict(aim=50,next=51,debit=5,sample=sample),dict(aim=70,next=70,debit=0,sample=sample)]
        x=check_design(seq,rows)
        self.assertEqual([(r['earlier'],r['later'],r['end'])for r in x],[(14,23,230),(34,43,230)])
        self.assertEqual(modify(seq,x[0],'move')[23],34)
        self.assertEqual(modify(seq,x[0],'move')[14],2)
        with self.assertRaises(Exception):check_design(seq,rows+rows)
        with self.assertRaises(Exception):check_design(seq[:199],rows)
        with self.assertRaises(Exception):check_design(seq,[rows[0]|dict(sample=[])])
        seq[22]=32
        with self.assertRaises(Exception):check_design(seq,rows)
    def test_repeated_buttons(self):
        r=dict(aim=30,next=30,debit=1,sample=[dict(unlocked=False,cooldown=.01)])
        seq=[0]*220;seq[9:11]=[32,32]
        with self.assertRaises(Exception):check_design(seq,[r])
        with self.assertRaises(Exception):check_design([3]*220,[r])
if __name__=='__main__':unittest.main()
