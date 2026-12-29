"""Codec and evaluation regression tests. No live assets or native game are required."""
import io
from pathlib import Path
import tempfile
import struct
import unittest
from pursuit_report import GATE
from pursuit_live import read_actions,header


def trace(command=2,issued=2,flags=7,phase=0):
    encoded=bytes([1])*32
    hdr=struct.pack("<8sqi",b"SGSTUDY1",1000,2)+b"AB"+struct.pack("<i",32)+encoded
    gate=GATE.pack(0,phase,-1,-1,0,0,.2,4,2)+struct.pack("<6f4i",*([0]*10))
    return hdr+gate+struct.pack("<6i",command,issued,flags,-1,-1,0)+struct.pack("<6i",-1,1,0,0,0,0)


class Verification(unittest.TestCase):
    def validate(self,value):
        with tempfile.TemporaryDirectory()as d:
            f=Path(d)/"memo.bin";f.write_bytes(value)
            return read_actions(f,b"AB",bytes([1])*32)

    def test_minimal(self):
        states,meta=self.validate(trace())
        self.assertEqual(states[0]["unmodified"],2)
        self.assertEqual(meta["allocations"],0)

    def test_command_tampering(self):
        for trial in [trace(issued=18),trace(flags=31),trace(flags=39),trace()[:-2],trace()+b"X"]:
            with self.assertRaises(ValueError):
                self.validate(trial)

    def test_different_bank(self):
        with self.assertRaises(ValueError):
            header(io.BytesIO(trace()),b"CD",bytes([1])*32)
        with self.assertRaises(ValueError):
            header(io.BytesIO(trace()),b"AB",bytes(32))


if __name__=="__main__":unittest.main()
