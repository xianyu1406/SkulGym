import unittest
from native_port import actions_input,NativePort
from tape_packet import unpack
from itertools import count

class LiveInput(unittest.TestCase):
    def test_mixed(self):
        for x in (1,64,0,1<<17):
            self.assertEqual(unpack(actions_input(x,3,1),3),[x])
        x=[2,64,65,4,80]
        self.assertEqual(unpack(actions_input(iter(x),10,len(x)),10),x)
    def test_limit(self):
        with self.assertRaises(RuntimeError):actions_input([64]*10,0,9)
        with self.assertRaises(ValueError):actions_input(count(),100,400)
        for x in [[],[-7],[3],[12],[1<<18],[False]]:
            with self.assertRaises(ValueError):actions_input(x,0,3)
    def test_no_process_for_invalid(self):
        for a in (dict(case='not_a_case'),dict(limit=0),dict(limit=1200001),dict(limit=1.5),
            dict(wire='unknown'),dict(wire='dual',program='framefeed26'),dict(program='stock')):
            with self.assertRaises(RuntimeError):NativePort(**a)
if __name__=='__main__':unittest.main()
