import unittest
from real_capacity import allowance,unit,cpus,certified,here,sha,Guard,MODES


class PerLaunch(unittest.TestCase):
    def setUp(self):
        self.topology=dict(cores=[3<<(i*2)for i in range(16)],cache=[65535,65535<<16],allowed=list(range(32)))
        self.g=Guard()
        self.spec=dict(free=21000,available=18500,limit=41000,cpu=10,page_total=8000,storage={'E':8100,'D':31000},gpu_free=7000,system_disk=22000)
    def test_own_process(self):
        self.assertEqual(cpus(self.topology,'os',1),list(range(32)))
        self.assertEqual(cpus(self.topology,'group',4),list(range(16,32)))
        given=[cpus(self.topology,'pair',i)for i in range(1,7)]
        self.assertTrue(all(len(r)==4 for r in given))
        self.assertEqual(len({z for q in given for z in q}),24)
        self.assertTrue({0,1,2,3,16,17,18,19}.isdisjoint(z for q in given for z in q))
        with self.assertRaises(RuntimeError):cpus(self.topology,'pair',7)
    def test_missing_or_invalid(self):
        for q in ('other','all','unset'):
            with self.assertRaises(RuntimeError):unit('noncase',q,'tree',6000)
        for n in (-1,0,7,22):
            with self.assertRaises(RuntimeError):unit('badwidth','current','castle',38400,n)
        self.assertFalse(MODES['current'])
    def test_reserve(self):
        def check(a=(),**change):return allowance(self.g,dict(self.spec,**change),a,6,1408,175,'E')
        want=self.g.instance*6+self.g.commit+1408
        self.assertEqual(check(available=want)['commit_margin'],0)
        self.assertFalse(check(available=want)['causes'])
        self.assertTrue(check(available=want-1)['causes'])
        for k in range(1,6):
            q=[620+i for i in range(k)]
            self.assertEqual(check(q,available=want-sum(q))['commit_margin'],0)
        self.assertTrue(check([self.g.ceiling+1])['causes'])
        self.assertTrue(check(free=14000)['causes'])
        self.assertTrue(check(gpu_free=2000)['causes'])
        self.assertTrue(check(system_disk=11000)['causes'])
        self.assertTrue(check(storage={'D':20000,'E':7000})['causes'])
        self.assertTrue(check(cpu=56)['causes'])
        self.assertTrue(check(available=want,limit=56000)['causes'])
    def test_strict_case(self):
        c=dict(program='x',samples=4,eligible=True,highest=760,reserve=1088,method=sha(here/'real_capacity_review.py'),
               case='tree',frames=6000,setting='current',placement='os')
        v={'financial14':'x'};r=unit('example','current','tree',6000,6)
        g=certified(r,c,v)
        for k in ('commit','ram','gpu','data_disk','sys_disk','increased_page'):
            self.assertEqual(getattr(g,k),getattr(self.g,k))
        self.assertLess(g.ceiling,g.instance)
        for bad in (dict(case='castle'),dict(frames=6001),dict(threads=0),dict(build='stock'),dict(setting='compact'),dict(placement='pair')):
            with self.assertRaises(RuntimeError):certified(dict(r,**bad),c,v)
        for bad in (dict(program='z'),dict(samples=3),dict(eligible=False),dict(reserve=900),dict(method='old')):
            with self.assertRaises(RuntimeError):certified(r,dict(c,**bad),v)

if __name__=='__main__':unittest.main()
