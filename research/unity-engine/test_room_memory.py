import unittest
from room_memory import budget,summarize,point
from long_resource import aggregate,decision,feasible

def sample(label,current,peak):
    return dict(processes={'1':dict(phase=label,pid=42,rss=current-2,private=current,peak_private=peak,cpu=1.)},
         available=14300,free=15300,gpu_free=4250,system_disk=14000,pressure=[],early=[],page_total=8200)
def record():
    return [sample('boot',550,560),sample('reset0',635,650),sample('Map/1/12',726,755),sample('Map/1/24',819,825),
       sample('Map/2/36',879,933),sample('Map/2/48',408,935)]
class ProcessResources(unittest.TestCase):
    def test_shutdown_release_is_not_working_memory(self):
        t=budget(record(),[48]);x=summarize(t)
        p=x['rows'][0]
        self.assertEqual(p['observed_change'],153)
        self.assertEqual(p['closing_low'],408)
        self.assertEqual(p['last_active_ack'],36)
        self.assertEqual(p['live_max'],879)
        self.assertEqual(x['highest'],935)
    def test_invalid_or_nonmonotone(self):
        with self.assertRaises(ValueError):point('Map/1/250',100)
        for change in ['late','relabel','safety','release']:
            d=record()
            if change=='late':d[-1]['processes']['1']['phase']='a/1/3'
            elif change=='relabel':d[2]['processes']['1']['pid']=5
            elif change=='release':d[-1]['processes']['1']['peak_private']=120
            else:
                d[0]['early']=['pressure']
                self.assertTrue(summarize(budget(d,[48]))['pressure'])
                continue
            with self.assertRaises(ValueError):budget(d,[48])
    def test_read_fields_never_carry_over(self):
        t=budget(record(),[48])
        one=dict(slot=1,n=48,budget=48,meter='a',cause='budget',elapsed=1.,start=0,end=1.,cpu=1.,
                 not_confirmed=0,controls_in_combat=26,confirmed_in_combat=30,open_static=3,decided=28,
                 room=2,bosses=0,p99=3900.,max_heap=104,heap_observations=1)
        x=aggregate([one],t,13.,14.,1)
        self.assertEqual(x['controls_hz'],48)
        self.assertEqual(x['exposed'],26)
        self.assertTrue(decision(x)['advance'])
        s=aggregate([dict(one,not_confirmed=3)],t,13.,14.,1)
        self.assertEqual(s['valid_hz'],45)
        self.assertFalse(decision(s)['advance'])
        self.assertFalse(decision(x,x)['advance'])
    def test_early_death_cannot_authorize_more_clients(self):
        rows=[dict(width=i,qualified=True,advance=True,lanes=[dict(n=5,budget=9)],summary=dict(peak=805,
            all_confirmed=True,pressure=False))for i in range(1,5)]
        self.assertIsNone(feasible(rows,5))
        for v in rows:v['lanes'][0]['n']=9
        self.assertEqual(feasible(rows,5),805)
        rows[2]['advance']=False
        with self.assertRaises(ValueError):feasible(rows,5)
if __name__=='__main__':unittest.main()
