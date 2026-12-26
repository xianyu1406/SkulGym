from load_intervals import HEADER,EVENT,parse,grade
import unittest

def series(enabled=True):
    a=HEADER.pack(1,10,14,3,int(enabled),6000,0)
    return a+EVENT.pack(11,1,0,0,20,80,100 if enabled else 80)+EVENT.pack(12,1,1,1,21,200,200)+EVENT.pack(13,0,1,1,21,205,205)

def examples():
    rows=[]
    for a in ('accelerated','hybrid','reference','waiting','virtual'):
        for _ in range(2):
            t=1.5 if a!='reference'else 2.
            rows.append(dict(arm=a,identity=str(len(rows)),updates=95,fixed=34,seconds=t,missing=60,wait=.8,
                             first_trajectory_mismatch=927,virtual_reads=100,profile=True,complete=True,safe=True))
    return rows

class Preparer(unittest.TestCase):
    def test_alignment(self):
        x=parse(series())
        self.assertEqual(x['waited_s'],20/6000)
        self.assertEqual(x['waits'],1)
        self.assertEqual(parse(series(False))['waits'],0)
    def test_tamper(self):
        a=series()
        for b in (a[:-1],series(False)[:HEADER.size]+a[HEADER.size:],
                  a[:-EVENT.size]+EVENT.pack(13,0,1,0,20,205,210),
                  a[:-EVENT.size]+EVENT.pack(13,1,1,1,21,205,251)):
            with self.assertRaises(ValueError):parse(b)
    def test_dual_criterion(self):
        g=examples()
        self.assertTrue(grade(g,True)['qualified'])
        for key,bad in [('seconds',3),('fixed',67),('updates',330),('profile',False),('wait',0),
                       ('complete',False),('safe',False),('virtual_reads',0)]:
            y=examples();y[2][key]=bad
            with self.subTest(key=key):self.assertFalse(grade(y,True)['qualified'])
