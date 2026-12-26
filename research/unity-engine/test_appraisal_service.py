from appraisal_service import configure,ARMS
from unittest import TestCase
from sample_lab import settings

class Application(TestCase):
    def test_only_measurement_and_cost_path_differ(self):
        for key in ARMS:
            opt=configure('trial','isolated','castle',6000,key)
            self.assertEqual((opt.threads,opt.slots,opt.repeats,opt.batch,opt.mode),(1,1,1,960,'auto'))
            self.assertIsNone(opt.tape)
            self.assertEqual(settings('required'),{k:v for k,v in opt.extra.items()if k not in ('LAB_ENTRYIO','LAB_PREDICATE')})
            self.assertEqual(set(opt.extra)-set(settings('required')),{'LAB_ENTRYIO','LAB_PREDICATE'})
    def test_extended_budget(self):
        z=configure('extended','box','castle',288000,'both',True)
        self.assertEqual((z.timeout,z.batch,z.threads,z.repeats,z.slots),(2100,960,1,1,1))
        self.assertFalse(z.tape or z.panel or z.emit)
        self.assertEqual(z.extra['LAB_PREDICATE'],'memo')
        self.assertEqual(z.extra['LAB_ENTRYIO'],'stream')
        with self.assertRaises(RuntimeError):configure('extended','box','castle',288001,'both',True)
        with self.assertRaises(RuntimeError):configure('extended','box','tree',288000,'both',True)
    def test_invalid(self):
        with self.assertRaises(RuntimeError):configure('trial','box','castle',2000,'arbitrary')
        with self.assertRaises(RuntimeError):configure('trial','box','castle',121000,'both')
