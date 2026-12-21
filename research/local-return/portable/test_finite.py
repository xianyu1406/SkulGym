"""Adversarial fixtures for the portable solver. No game integration."""

import unittest
from fractions import Fraction as F
from finite_control import exact, Outcome, Option, SearchBudgetExceeded, UnknownModel
from decision_fixtures import Hazard, CollectionTask, Portfolio, decisions, risk_fixture


class Graph:
    def __init__(self, options):
        self.options = options

    def terminal(self, state, goal):
        if state == goal:
            return True
        if state == "lost":
            return False
        return None

    def choices(self, state, goal):
        return self.options


def move(name="go", target="goal", p=F(1), cost=0, duration=1):
    return Option(name, (Outcome(target, p, cost, duration),))


class Tests(unittest.TestCase):
    def test_conditional_counterexample(self):
        v = risk_fixture(F(7, 10), F(3, 10), F(3, 4), F(1, 2), F(1))
        self.assertLess(v["label_brier"], v["untreated_brier"])
        self.assertEqual(v["forecast_success"], F(51, 200))
        self.assertEqual(v["untreated_success"], F(231, 400))
        self.assertEqual(v["optimal"], v["untreated_success"])

    def test_full_state_space(self):
        self.assertEqual(sum(len(results) for _, _, results in decisions()), 768)

    def test_reverse_goal(self):
        s = Portfolio(2, 1, False, False)
        env = CollectionTask()
        a = exact(env, s, "pass", 3)
        b = exact(env, s, "collect", 3)
        self.assertEqual((a.action, b.action), ("try", "support"))
        self.assertEqual(exact(env, s, "pass", 3), a)
        self.assertEqual(exact(CollectionTask(), s, "collect", 3), b)

    def test_unknown(self):
        for options in (None, [Option("missing", ())], [move(p=F(1, 2))]):
            with self.assertRaises(UnknownModel):
                exact(Graph(options), "state", "goal", 3)
        with self.assertRaises(ValueError):
            Portfolio(0, 0, False, None)

    def test_terminal_before_budget(self):
        g = Graph(None)
        self.assertEqual(exact(g, "goal", "goal", 0).value.success, F(1))
        self.assertEqual(exact(g, "lost", "goal", 0).status, "failed")
        self.assertEqual(exact(g, "anything", "goal", 0).status, "expired")

    def test_hard_limit(self):
        slow = Graph([move(duration=2)])
        self.assertEqual(exact(slow, "s", "goal", 1).status, "no_feasible_move")
        self.assertEqual(exact(slow, "s", "goal", 2).value.success, 1)

    def test_recursion(self):
        g = Graph([move("loop", "s")])
        self.assertEqual(exact(g, "s", "goal", 5).states, 6)
        with self.assertRaises(SearchBudgetExceeded):
            exact(g, "s", "goal", 5, max_states=3)
        with self.assertRaises(ValueError):
            exact(g, "s", "goal", -5)

    def test_resource_ties(self):
        options = [move("z"), move("a", cost=1), move("b", duration=2)]
        a = exact(Graph(options), "s", "goal", 3)
        self.assertEqual(a.action, "z")
        self.assertEqual(a, exact(Graph(list(reversed(options))), "s", "goal", 3))

    def test_goal_first(self):
        m = Graph([move("risk", cost=10), move("give_up", "lost")])
        self.assertEqual(exact(m, "s", "goal", 1).action, "risk")
        with self.assertRaises(ValueError):
            exact(m, "s", "goal", 3, choose=lambda *a: "unknown")

    def test_corrupt(self):
        for options in (
            [move(), move()],
            [move(p=-1)],
            [move(p=1.0)],
            [move(duration=0)],
            [move(cost=-1)],
            [move(name=" ")],
        ):
            with self.assertRaises(ValueError):
                exact(Graph(options), "s", "goal", 1)

    def test_cost_aggregation(self):
        q = Option("jump", (Outcome("goal", F(1, 3), F(2), 2), Outcome("lost", F(2, 3), F(1), 1)))
        v = exact(Graph([q]), "s", "goal", 2)
        self.assertEqual(
            (v.value.success, v.value.harm, v.value.duration), (F(1, 3), F(4, 3), F(4, 3))
        )

    def test_reverse_ranking(self):
        found = risk_fixture(F(7, 10), F(3, 10), F(3, 4), F(1), F(1))
        self.assertEqual(found["forecast_schedule"], 2)
        # Cases may tie even with different ranks.
        a = risk_fixture(F(7, 10), F(3, 10), F(0), F(0), F(1))
        self.assertEqual(a["forecast_success"], a["untreated_success"])


if __name__ == "__main__":
    unittest.main()
