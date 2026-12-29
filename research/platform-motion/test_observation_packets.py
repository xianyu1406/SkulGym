import hashlib
from pathlib import Path
import struct
import tempfile
import unittest

from observation_packets import (DAMAGE, DFIELDS, HEADER, TAIL, REQUEST, damage_rows, ground_rows, gate,
                                 verify_visits, verify_follow, contact_checks)


def make_contact(incoming=False):
    row = dict.fromkeys(DFIELDS, 0)
    row.update(tick=3, owner=31, victim=-9, raw=47, credit=35, result=1, reading=-1, elapsed=400)
    if incoming:
        row.update(index=1, incoming=1, raw=0, reading=2, credit=0, result=0)
    return row


def payload(rows):
    data = HEADER.pack(b"SGDMG001", 10000000)
    for q in rows:
        data += DAMAGE.pack(*(q[k] for k in DFIELDS))
    return data + TAIL.pack(-1, len(rows), 0, 24)


def solve_chunk(tick=3, index=0, number=11):
    data = REQUEST.pack(2, index, tick, 2, 2, 8, 7.875, 10, 9.2, -1, .25, 1, 1, number, 1, 0, 0,
                        1, 0, 1, 0, 0, 0)
    return struct.pack("<i", len(data)) + data + hashlib.sha256(data).digest()


def block(chunks, omitted=0):
    return (b"SGROUT02\x02\x00\x00\x00" + b"".join(chunks) +
            struct.pack("<4i2q", -1, len(chunks) + omitted, len(chunks), omitted, 35, 10000))


class PacketAudits(unittest.TestCase):
    def file(self, data):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = Path(tmp.name) / "probe.bin"
        p.write_bytes(data)
        return p

    def test_damage_wire(self):
        rows = [make_contact(), make_contact(True)]
        self.assertEqual(DAMAGE.size, 152)
        read, timing = damage_rows(self.file(payload(rows)))
        self.assertEqual(read, rows)
        self.assertEqual(timing["events"], 2)

    def test_corrupt_contact(self):
        data = payload([make_contact()])
        for bad in (data[:10], data[:-3], data + b"x", b"x" + data[1:],
                    payload([make_contact(True)]), payload([dict(make_contact(), critical=2)])):
            with self.assertRaises(ValueError):
                damage_rows(self.file(bad))

    def test_two_streams_and_clipping(self):
        raw = [make_contact(), make_contact(True)]
        a = [dict(seq="1", tick="3", victim="-9", amount="35")]
        b = [dict(number="1", last="3", reading="2", owner="31", projectile="0", amount="0", result="0")]
        counts = contact_checks(raw, a, b, 4)
        self.assertEqual(counts["totals"]["capped"], 1)
        self.assertEqual(counts["totals"]["in_false"], 1)
        self.assertEqual(counts["totals"]["in_zero"], 1)
        for new_a, new_b in (([], b), (a, []), (a, b + b), ([dict(a[0], amount="47")], b),
                             (a, [dict(b[0], result="1")]), (a, [dict(b[0], last="2")])):
            with self.assertRaises(ValueError):
                contact_checks(raw, new_a, new_b, 4)

    def test_snapshots(self):
        q, meta = ground_rows(self.file(block([solve_chunk()], 1)))
        self.assertEqual(meta["omitted"], 1)
        self.assertEqual(meta["attempted"], 2)
        self.assertEqual(q[0]["start"], 11)
        self.assertEqual(q[0]["goalX"], 7.875)
        self.assertEqual(ground_rows(self.file(block([])))[0], [])

    def test_corrupt_checks(self):
        good = block([solve_chunk()])
        for bad in (good[:-1], good + b"x", good[:20] + bytes([255]) + good[21:],
                    block([solve_chunk(index=1)]), block([solve_chunk(), solve_chunk(index=1)]),
                    good[:8] + b"\x01" + good[9:]):
            with self.assertRaises(ValueError):
                ground_rows(self.file(bad))

    def test_alignment_preserves_query_id(self):
        orig = ground_rows(self.file(block([solve_chunk()])))[0]
        attempted = ground_rows(self.file(block([solve_chunk(2), solve_chunk(3, 1)])))[0]
        self.assertEqual(orig[0], attempted[1])
        bids = [dict(tick=str(k), room="2", version="2", start="11", goal="8", goalX="7.875", effective="6")
                for k in (2, 3)]
        cases = [dict(tick=str(k), room="2", version="2", left="0", right="1", id=str(k - 2), hz="10000",
                      paired=str(k - 2), valid="1", complete="1", target="6", clone="1", compare="11",
                      op="2", copyMatch="1") for k in (2, 3)]
        states = {i: d for i, d in enumerate(cases, 2)}

        def call(old):
            return verify_visits(cases, 2, bids, attempted, old, [dict(tick="3")], states, 10000)

        self.assertEqual(call(orig)["paired_same"], 1)
        with self.assertRaises(ValueError):
            call([dict(orig[0], hash="changed")])

    def test_command_layers(self):
        s = dict(tick=17, room=3, version=6, dash=1, evade=0, held=2, ground=1, air=0, ceiling=0, proposedMask=2)
        self.assertEqual(gate(34, s, 1), 34)
        self.assertEqual(gate(34, s, 2), 2)
        self.assertEqual(gate(33, s, 1), 1)
        self.assertEqual(gate(24, s, 2), 24)
        self.assertEqual(gate(24, dict(s, held=16), 2), 8)
        self.assertEqual(gate(24, dict(s, ceiling=1), 2), 8)
        self.assertEqual(gate(24, dict(s, ground=0, air=1), 2), 8)
        with self.assertRaises(ValueError):
            gate(3, s, 2)
        row = dict(tick=17, room=3, version=6, held=2, age=0, raw=34, after=2, lastDash=2)
        q = verify_follow([row], {17: s}, [0] * 17 + [1])
        self.assertEqual(q["changed_after_gate"], 1)
        self.assertEqual(q["changed_by_gate"], 1)
        with self.assertRaises(ValueError):
            verify_follow([row, row], {17: s}, [0] * 17 + [1])


if __name__ == "__main__":
    unittest.main()
