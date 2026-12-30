import unittest

from jump_witness import LAUNCH
from paired_transition import check_assignment,arm,disposition


def visit(mode):
    key=24 if mode=="commit"else 0
    command=dict(closed=2,now=0,before=0,source=4,target=8)
    q=dict(tick=2,op=2,why="review",planned=24,new_first=24,old_first=0,old_leave=-1,new_leave=1,
        source=4,target=8,new_deck=8,new_wall=0,new_exposed=0,new_warnings=0,new_roof=0,
        current=0,new_land=32,valid=1,complete=1,known=1)
    state=dict(t=2,held=0,guard=False,active=1,body_live=True,locked=False,sampled=262143,meta=515,
        floor=4,deck=1,key=key)|dict.fromkeys(LAUNCH,0)
    log=dict(tick=2,reference=2,base=0,issued=key,drops=0,events=0,adopted=0,prior=0,air=0,
        reason=mode,flag=int(mode=="commit"))
    return [command],[q],[log],{2:(0,False)},[2]if key else [],mode,{2:state}


class PairedReleaseTest(unittest.TestCase):
    def test_opportunity_fixed_across_conditions(self):
        for mode in ("commit","hold"):
            self.assertEqual(check_assignment(*visit(mode)),[2])

    def test_initial_letter_mandatory(self):
        arm(b"SGARM001\x00","hold")
        arm(b"SGARM001\x01","commit")
        for raw in (b"",b"SGARM001\x01",b"SGARM001\x00x"):
            with self.assertRaises(ValueError):arm(raw,"hold")

    def test_never_a_turn_or_active_attack(self):
        notices,decl,_,_,_,_,_=visit("hold")
        for key in range(256):
            result=disposition(dict(notices[0],now=key),decl[0],{2:(key,False)},False)
            self.assertEqual(result=="ready",key in (0,8))
        self.assertEqual(disposition(notices[0],decl[0],{2:(0,False)},True),"used")

    def test_prior_trajectory_and_new_ability(self):
        n,q,_,b,_,_,_=visit("hold")
        self.assertEqual(disposition(n[0],dict(q[0],old_leave=5),b,False),"old_motion")
        self.assertEqual(disposition(n[0],dict(q[0],op=1),b,False),"separate_motion")
        self.assertEqual(disposition(n[0],dict(q[0],new_first=2),b,False),"different_key")
        self.assertEqual(disposition(n[0],q[0],{2:(0,True)},False),"terminal")

    def test_no_authority_on_uncertainty(self):
        for k,v in dict(known=0,new_warnings=1,new_wall=2,new_deck=5,new_exposed=1,new_leave=2).items():
            seq=visit("commit");seq[1][0][k]=v
            with self.subTest(k),self.assertRaises(ValueError):check_assignment(*seq)

    def test_can_never_treat_hold_as_commit(self):
        a=visit("hold")
        with self.assertRaises(ValueError):check_assignment(*a[:5],"commit",a[-1])
        a=visit("commit")
        with self.assertRaises(ValueError):check_assignment(*a[:5],"hold",a[-1])

    def test_repeated_qualifying_offer_stays_unchanged(self):
        n,q,l,b,changes,mode,state=visit("commit")
        n.append(dict(n[0],closed=8));q.append(dict(q[0],tick=8))
        l.append(dict(l[0],tick=8,reference=8,reason="used",issued=0,flag=0))
        b[8]=(0,False);state[8]=dict(state[2],t=8,key=0)
        self.assertEqual(check_assignment(n,q,l,b,changes,mode,state),[2])


if __name__=="__main__":
    unittest.main()
