import unittest
from command_receipts import Receiver,Context,load_rates


class PortableFeedback(unittest.TestCase):
    def test_swap_is_censored(self):
        model=Receiver()
        context=Context(False,"unknown")
        self.assertEqual(model.issue(2,7,"go",context).probability,.5)
        self.assertEqual(model.receive(3,8,"go",False),"censored")
        self.assertEqual(model.observed,0)
        self.assertFalse(model.estimate(context).group_known)

    def test_readback_is_necessary(self):
        model=Receiver();context=Context(True,"busy")
        for reason in ((2,7,"other",True),(5,7,"push",True),(2,7,"push",None)):
            m=Receiver()
            m.issue(1,7,"push",context)
            self.assertEqual(m.receive(*reason),"censored")
            self.assertEqual(m.estimate(context).observations,0)
        model.issue(4,7,"go",context)
        model.interrupt()
        self.assertEqual(model.excluded,1)
        self.assertEqual(model.receive(5,7,"go",True),"unsolicited")

    def test_delay_and_double_accounting(self):
        r=Receiver();c=Context(True,"press")
        r.issue(0,7,"start",c)
        with self.assertRaises(ValueError):r.issue(1,7,"start",c)
        with self.assertRaises(ValueError):r.receive(0,7,"start",True)
        self.assertEqual(r.receive(1,7,"start",False),"not_started")
        self.assertEqual(r.receive(1,7,"start",True),"unsolicited")
        self.assertEqual(r.estimate(c).observations,1)
        self.assertLess(r.estimate(c).probability,.5)
        self.assertTrue(r.estimate(Context(False,"press")).group_known)
        self.assertEqual(r.estimate(Context(False,"press")).observations,0)

    def test_serialization(self):
        r=Receiver();c=Context(False,"plain")
        r.issue(12,7,1,c);r.receive(13,7,1,True)
        bank=r.bank.export()
        self.assertEqual(Receiver(bank).estimate(c),r.estimate(c))
        self.assertFalse(r.estimate(Context(False,"new")).group_known)
        self.assertEqual(r.estimate(Context(False,"new")).parents,1)
        with self.assertRaises(ValueError):load_rates(bank[:-1])
        with self.assertRaises(ValueError):load_rates(bank+bank)
        with self.assertRaises(ValueError):load_rates([[[], 4, 3]])
        with self.assertRaises(ValueError):load_rates([[[True,"c"], 0, 1]])
        with self.assertRaises(ValueError):Context(0,"a")


if __name__=="__main__":
    unittest.main()
