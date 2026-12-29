import dataclasses
import gzip
import tempfile
from pathlib import Path
import unittest
from transfer_receipts import Frame, ReceiptMonitor, ROW, HEADER, SIGNALS, run, wire, iter_frames


def step(t, **other):
    names={"grounded","readable","requested","guided"}
    if t==0:
        names.update(("press","prior_released","was_submitted"))
    else:
        names.add("quiet")
        if t>1:
            names.add("prior_released")
    if t>=3:
        names.add("can_start")
    code=sum(1 << SIGNALS.index(v) for v in names)
    row=Frame(t,1,1,2,0,5,9,11,9,10,0,0,1,2 if t==1 else 0,2 if t==0 else 0,t,code)
    return dataclasses.replace(row,**other)


class IndependentReceipt(unittest.TestCase):
    def test_eligibility(self):
        r=run(step(t) for t in range(9))
        self.assertEqual(r,(9,[(0,3,9)]))
        self.assertEqual(run([step(0),step(1),step(2)],1)[1],[(0,2,8)])

    def test_raw_equivalence(self):
        self.assertEqual(run([step(0),step(1,executed=2)])[1],[(0,1,1)])
        self.assertEqual(run([step(0),step(1,held=0)])[1],[(0,1,3)])
        self.assertEqual(run([step(0),step(1,floor=10)])[1],[(0,1,4)])
        self.assertEqual(run([step(0),step(1,goal=3)])[1],[(0,1,6)])
        self.assertEqual(run([step(0),step(1,room=3)])[1],[(0,1,2)])

    def test_preemptions(self):
        x=step(1)
        for name,reason in (("quiet",7),("requested",5)):
            changed=dataclasses.replace(x,signals=x.signals & ~(1<<SIGNALS.index(name)))
            self.assertEqual(run([step(0),changed])[1],[(0,1,reason)])
        self.assertEqual(run([step(0)])[1],[(0,1,10)])
        self.assertEqual(run([step(0,signals=0)])[1],[])

    def test_reset_and_wire(self):
        m=ReceiptMonitor()
        m.observe(step(0))
        self.assertIsNotNone(m.finish())
        self.assertIsNone(m.finish())
        self.assertEqual(wire([])[:8],b"SGOFFER2")
        self.assertEqual(len(wire([(0,1,1)])),32)
        with self.assertRaises(ValueError):
            wire([(3,1,9)])
        with self.assertRaises(ValueError):
            run([step(1)])

    def test_data_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"case.gz"
            seq=[step(t) for t in range(8)]
            wire_data=HEADER.pack(b"SGOFFER1",len(seq),1)+b"".join(ROW.pack(*dataclasses.astuple(r)) for r in seq)
            path.write_bytes(gzip.compress(wire_data))
            self.assertEqual(list(iter_frames(path)),seq)
            for data in (b"",wire_data+b" ",wire_data[:-1]):
                path.write_bytes(gzip.compress(data))
                with self.assertRaises(ValueError):
                    list(iter_frames(path))


if __name__ == "__main__":
    unittest.main()
