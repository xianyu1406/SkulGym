from overlap_choice import rank
import unittest
def offer(n,d,hz,cold,cpu=9.,p=950.):
    return dict(width=n,depth=d,case='room',active_hz=hz,cold_hz=cold,floor_cold=cold*.94,
        floor_rate=hz*.98,qualified=True,problems=[],batches=2,cpu10k=cpu,p99=p,group_private=n*740.,outside_s=8.)
class Schedule(unittest.TestCase):
    def test_tradeoff(self):
        rows=[offer(3,1,1200,600),offer(6,1,2000,810),offer(6,3,1800,1300)]
        self.assertEqual(rank(rows,'cold',8)['choice']['depth'],3)
        self.assertEqual(rank(rows,'throughput',8)['choice']['depth'],1)
        self.assertEqual(rank(rows,'throughput',4)['choice']['width'],3)
        rows[-1]['problems']=['paging change']
        self.assertEqual(rank(rows,'cold',8)['choice']['depth'],1)
        rows[1]['qualified']=False
        self.assertEqual(rank(rows,'cold',8)['choice']['width'],3)
        rows[0]['qualified']=False
        self.assertIsNone(rank(rows,'cold',8))
    def test_tie_and_uncertainty(self):
        a=offer(4,1,3100,810,9.5);b=offer(4,3,3060,1090,8.5)
        self.assertEqual(rank([a,b],'throughput',6)['choice']['depth'],3)
        b['floor_rate']=2000
        self.assertFalse(rank([a,b],'throughput',6)['stable_selection'])
    def test_bad_scope(self):
        a=offer(6,1,1400,425)
        for x in ([a,a],[a,a|dict(case='boss',depth=3)],[a|dict(batches=1)],[a|dict(floor_rate=2000)]):
            with self.assertRaises(ValueError):rank(x,'cold',8)
if __name__=='__main__':unittest.main()
