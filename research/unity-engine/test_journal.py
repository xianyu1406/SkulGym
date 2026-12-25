from journal_review import lines,sequence,rotations
from journal_trial import options
from collections import Counter
from unittest import TestCase

class Journal(TestCase):
    def test_duration_and_byte_accounting(self):
        body='{"frame":42,"message":"已收到"}\n'.encode('utf8')
        row=dict(frame=42,id=0,bytes=len(body),cumulative=len(body),nativeTicks=110,candidateTicks=13,frequency=1000)
        z=lines(body,[row],'audit',1000)
        self.assertEqual(z['above100ms'],{'nativeTicks':1,'candidateTicks':0})
        for alter in [{'bytes':len(body)-1},{'frame':40},{'id':2},{'nativeTicks':-1}]:
            with self.assertRaises(RuntimeError):lines(body,[dict(row,**alter)],'audit',1000)
        with self.assertRaises(RuntimeError):lines(body,[row],'stream',1000)
        with self.assertRaises(RuntimeError):lines(body,[],'audit',1000)
    def test_balanced_order(self):
        assignment=sequence()
        for p in range(4):self.assertEqual(len({q[p]for q in assignment}),4)
        transitions=Counter((a,b)for q in assignment for a,b in zip(q,q[1:]))
        self.assertEqual(len(transitions),12)
        self.assertEqual(set(transitions.values()),{1})
        self.assertEqual({k for k,x in options('original').items()if x!=options('both')[k]},{'LAB_ENTRYIO','LAB_PREDICATE'})
    def test_multiplicative_cost(self):
        records=[]
        for role in sum(sequence(),[]):
            x={'original':1,'text':2,'file':3,'both':6}[role]
            records.append(dict(role=role,rate=x,combat=x,inclusive=x,cpu=x,memory=x,p99=x,progress=x,max_core=x))
        r=rotations(records)
        self.assertAlmostEqual(r['rate']['ratios']['both_vs_old']['estimate'],6.)
        self.assertAlmostEqual(r['rate']['ratios']['interaction']['estimate'],1.)
        records[-1]['combat']=0
        self.assertIsNone(rotations(records)['combat']['ratios'])
