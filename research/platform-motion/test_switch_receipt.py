import unittest

from switch_receipt import target_change, certify, reconstruct


def row(t, support=2, target=7):
    return dict(tick=str(t), mask="2", held="2", sampled="262143", room="3", version="2",
                actorReady="1", inputLock="0", fought="1", battleActor=str(target), requested="1",
                to=str(support), nextForm="next", head="old", ground="0", source="1", target="2",
                x="7", vx="5", dt="0.0166", width=".2", age="12", facing="-1")


class TestReceipt(unittest.TestCase):
    def test_different_changes(self):
        a = row(0)
        self.assertEqual(target_change(a,row(1)),"neither")
        self.assertEqual(target_change(a,row(1,1)),"support_only")
        self.assertEqual(target_change(a,row(1,2,8)),"enemy_only")
        self.assertEqual(target_change(a,row(1,5,9)),"both")
        self.assertEqual(target_change(a,dict(row(1,1),fought="0")),"no_battle_pair_shift")
        self.assertEqual(target_change(a,dict(row(1,1),held="0")),"unconfirmed")

    def test_missing(self):
        for b in (row(2),dict(row(1),room="9"),dict(row(1),version="3"),
                  dict(row(1),requested="0"),dict(row(1),to="-1")):
            self.assertIsNone(target_change(row(0),b))

    def test_frozen_proposal(self):
        g={(3,2,1):(7,10,2),(3,2,2):(4,7,4)}
        data={"next":[dict(t=t,z=-.7,half=.2,phase="ground") for t in (0,10,20,30)]}
        request=dict(voluntary="1",proposed="513",issued="0")
        observed=reconstruct(row(28),request,g,data)
        self.assertEqual(observed["sources"],[0,10])
        self.assertTrue(observed["warn"])
        self.assertFalse(reconstruct(row(28),dict(request,voluntary="0"),g,data)["warn"])
        receipt=dict(tick="28",cases="2",priorGround="2",outside="2",inside="1",high="1",lastSample="10",prediction=".700002")
        self.assertLess(certify(observed,receipt),.00001)
        for k in receipt:
            if k=="tick":continue
            with self.assertRaises(ValueError):
                certify(observed,{**receipt,k:"-8"})

    def test_bad_contact(self):
        unbound = reconstruct(row(28),{}, {}, {})
        self.assertFalse(unbound["warn"])
        self.assertEqual(unbound["predictions"]["both"],0)
