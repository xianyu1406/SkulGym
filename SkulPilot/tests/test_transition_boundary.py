"""The stopping policy only consumes completed command batches."""
import unittest
from pilot.transition_boundary import TransitionBoundary


def ready(mode):
    b=TransitionBoundary(mode)
    for i in range(34):
        assert not b.observe(dict(frame=i*360,room=3,map="old",blocked=True,dialogue=False))
    return b


def row(k=34, current="next", room=3):
    return dict(frame=k*360,room=room,map=current,blocked=True,dialogue=False)


class TestBoundary(unittest.TestCase):
    def test_pair(self):
        early,late=ready("early"),ready("late")
        self.assertTrue(early.observe(row()))
        self.assertFalse(late.observe(row()))
        self.assertTrue(late.observe(row(35)))
        self.assertEqual(late.report()["selected"]-early.report()["selected"],360)
        with self.assertRaises(ValueError):early.observe(row(35))

    def test_require_continuity(self):
        for state in (row(35,room=4),row(35,""),dict(row(35),blocked=False),dict(row(35),dialogue=True)):
            late=ready("late")
            self.assertFalse(late.observe(row()))
            self.assertFalse(late.observe(state))
            self.assertIsNone(late.report()["selected"])

    def test_visibility(self):
        early=ready("early")
        self.assertFalse(early.observe(row(current="")))
        self.assertTrue(early.observe(row(35,"old")))
        b=ready("late")
        self.assertFalse(b.observe(row()))
        self.assertFalse(b.observe(row(35,"different")))
        self.assertTrue(b.observe(row(36,"different")))

    def test_lower_bound(self):
        early=TransitionBoundary("early")
        for i in range(34):
            self.assertFalse(early.observe(row(i,str(i))))
        self.assertTrue(early.observe(row(34)))

    def test_invalid(self):
        with self.assertRaises(ValueError):TransitionBoundary("overflow")
        with self.assertRaises(ValueError):TransitionBoundary("early").observe(row())
        with self.assertRaises(ValueError):ready("late").observe(row(35))
        with self.assertRaises(ValueError):ready("early").observe(dict(row(),blocked=1))
