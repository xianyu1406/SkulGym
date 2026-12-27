import unittest
import struct
from transition_intervals import records,summarize

class Timers(unittest.TestCase):
    def test_accounting(self):
        a=[(t,0,.25)for t in range(10,34)]+[(33,0,.25),(33,1,.25),(72,2,.1)]
        payload=struct.pack('<8i',*([1]*8))+b''.join(struct.pack('<2if',*x)for x in a)+struct.pack('<i',len(a))
        z=summarize(records(payload),7,list(range(51)),[True]*50)
        self.assertEqual(z['within_function_repeat'],1)
        self.assertEqual((z['simultaneous'],z['covered'],z['discarded']),(1,24,1))
        self.assertEqual(z['frozen_covered'],24)
        self.assertEqual(z['long_spans'],1)
        self.assertAlmostEqual(z['long_median']['prior_s'],.25)
        self.assertEqual(z['summed_unique'],6)
        with self.assertRaises(ValueError):records(payload[:-1])
    def test_edge(self):
        v=summarize([(t,0,1/60.)for t in range(31)],0,list(range(32)),[0]*31)
        self.assertEqual(v['long_spans'],0)
        self.assertFalse(v['spans'][0]['complete'])
        with self.assertRaises(ValueError):summarize([(0,0,1),(0,1,2)],0,[0,1],[True])
