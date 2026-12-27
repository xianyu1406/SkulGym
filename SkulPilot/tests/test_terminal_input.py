import unittest
from pilot.autoplay import terminal_readout as evidence

class TestDevice(unittest.TestCase):
    def setUp(self):
        self.zero=dict(controls=1,queries=0,committed=0,physical=0,virtualOnly=0,firstVirtual=-1,firstMask=0)
        self.read=dict(controls=5,queries=3,committed=2,physical=1,virtualOnly=1,firstVirtual=3,firstMask=4096)
    def test_private_ui(self):
        d=evidence({'terminal':self.zero})
        self.assertEqual(evidence({'terminal':self.read},d),self.read)
        self.assertEqual(evidence({'terminal':self.read},self.read),self.read)
    def test_invalid(self):
        for change in (dict(controls=3),dict(committed=0),dict(physical=3),dict(virtualOnly=0),
            dict(firstMask=0),dict(firstMask=3),dict(firstMask=1<<18),dict(queries=True)):
            with self.assertRaises(RuntimeError):evidence({'terminal':self.read|change})
        with self.assertRaises(RuntimeError):evidence({'terminal':self.zero|dict(firstMask=1)})
        with self.assertRaises(RuntimeError):evidence({'terminal':self.zero},self.read)
        with self.assertRaises(RuntimeError):evidence({'terminal':self.read|dict(firstVirtual=2)},self.read)
if __name__=='__main__':unittest.main()
