import unittest
import numpy as np
import resource_window as r


def packet(rows,active=True,errors=0):
    h=r.HEADER.pack(b"SGASYN01",1000,8,140,3,1,int(active),int(active),len(rows),0,errors)
    return h+b"".join(r.EVENT.pack(*v) for v in rows)


def timeline():
    x=np.zeros(11,dtype=r.peak_phase.DT)
    x["wall"]=np.arange(1,12)*10
    x["private"][:4]=100*r.MIB
    x["private"][4:]=140*r.MIB
    return x


class TestSignals(unittest.TestCase):
    def test_adjacent_timer(self):
        rows,meta=r.decode(packet([(30,1,7,1,1,1),(60,2,7,1,1,1)]),1000,True)
        q=r.compare(rows,timeline(),1000)
        self.assertEqual(meta["off_main"],0)
        self.assertEqual(q["pairs"],1)
        self.assertEqual(q["covered"],3)
        self.assertEqual(q["other_covered"],2)
        self.assertEqual(q["peak_markers"][0]["active"],1)

    def test_shorter_than_interval(self):
        rows,_=r.decode(packet([(41,1,7,1,1,1),(44,2,7,1,1,3)]),1000,True)
        q=r.compare(rows,timeline(),1000)
        self.assertEqual(q["covered"],0)
        self.assertEqual(q["peak_markers"][0]["intersects"],1)

    def test_lifecycle_not_reused(self):
        rows,_=r.decode(packet([(20,1,12,1,1,1),(25,1,12,1,1,1),(27,2,12,1,1,1),
                (35,1,3,1,3,1),(36,4,3,1,3,1),(37,2,3,1,3,1),(38,1,7,1,4,1)]),1000,True)
        pairs,gaps=r.links(rows)
        self.assertEqual(len(pairs),0)
        self.assertEqual(gaps["unresolved"],{4:1})
        self.assertEqual(gaps["ambiguous_keys"],1)

    def test_bad_records(self):
        base=[(40,1,3,1,1,1)]
        for blob in (packet(base,False),packet(base,errors=1),packet(base+[(12,3,9,0,1,1)]),
                       packet(base)[:-1],packet([(39,0,4,1,1,1)])):
            with self.assertRaises(RuntimeError):r.decode(blob,1000,True)

    def test_quiet_process_is_not_success(self):
        q,m=r.decode(packet([],False),1000,False)
        self.assertEqual(m["events"],0)
        self.assertEqual(r.compare(q,timeline(),1000)["pairs"],0)
        self.assertEqual(r.compare(q,timeline(),1000)["other_total"],10)

    def test_repeated_token_after_end(self):
        rows,_=r.decode(packet([(25,1,8,1,0,1),(29,2,8,1,1,1),(32,1,8,1,1,1),(44,2,8,1,1,1)]),1000,True)
        self.assertEqual(len(r.links(rows)[0]),2)
