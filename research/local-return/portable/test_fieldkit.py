"""Independent invariants. No evaluation seeds or game telemetry are used."""

import math, unittest, random
from fieldkit import FailureMemory, shortest_path, ProgressMonitor, Event, reconcile
from benchmark import reach, run_queue, paired
from fixtures import Network, Task, SimQueue, ledger


class Paths(unittest.TestCase):
    def test_weighted(self):
        g = {0: [(2, 6), (1, 1)], 1: [(2, 1)], 2: []}
        self.assertEqual(shortest_path(g, 0, 2).path, (0, 1, 2))
        self.assertEqual(shortest_path(g, 0, 2, frozenset({(1, 2)})).cost, 6)
        self.assertEqual(shortest_path(g, 1, 1).path, (1,))
        self.assertIsNone(shortest_path(g, 2, 0).next_node)

    def test_time_and_direction(self):
        m = FailureMemory("leased", 2)
        m.fail("left", "right", 5)
        self.assertNotIn(("right", "left"), m.blocked(6))
        self.assertTrue(m.blocked(7))
        self.assertFalse(m.blocked(8))
        with self.assertRaises(ValueError):
            m.blocked(6)
        m.reset()
        self.assertFalse(m.blocked(0))

    def test_declared_recovery(self):
        m = FailureMemory("permanent")
        m.fail("start", "end", 5)
        self.assertTrue(m.blocked(500))
        m.success("start", "end", 501)
        self.assertFalse(m.blocked(502))

    def test_limits(self):
        for x in (float("inf"), -1, math.nan):
            with self.assertRaises(ValueError):
                shortest_path({0: [(1, x)]}, 0, 1)
        with self.assertRaises(RuntimeError):
            shortest_path({0: [(1, 1)]}, 0, 1, limit=0)

    def test_dead_end_needs_return(self):
        n = Network({0: [(1, 1), (3, 4)], 1: [(2, 1), (0, 1)], 3: [(2, 1)]}, 0, 2, {(1, 2): 99})
        ctrl = {"action_limit": 10, "ttl": 5}
        self.assertEqual(reach(n, "last", ctrl)[0]["goal"], 0)
        case = reach(n, "permanent", ctrl)[0]
        self.assertEqual(case["goal"], 1)
        self.assertEqual(case["backtrack"], 1)

    def test_temporary(self):
        n = Network({0: [(1, 1)]}, 0, 1, {(0, 1): 3})
        cfg = {"action_limit": 8, "ttl": 2}
        self.assertEqual(reach(n, "permanent", cfg)[0]["goal"], 0)
        self.assertEqual(reach(n, "leased", cfg)[0]["goal"], 1)

    def test_independent_distances(self):
        # Floyd-Warshall reference with asymmetric costs and full reachability check.
        for seed in (3, 5, 7, 11, 13):
            rng = random.Random(seed)
            N = 12
            g = {
                i: [(j, rng.randrange(1, 8)) for j in range(N) if i != j and rng.random() < 0.21]
                for i in range(N)
            }
            d = [[math.inf] * N for _ in g]
            for i in g:
                d[i][i] = 0
                for j, v in g[i]:
                    d[i][j] = v
            for k in range(N):
                for i in range(N):
                    for j in range(N):
                        d[i][j] = min(d[i][j], d[i][k] + d[k][j])
            for i in range(N):
                for j in range(N):
                    self.assertEqual(shortest_path(g, i, j).cost, d[i][j])


class Workflow(unittest.TestCase):
    def test_context(self):
        d = ProgressMonitor()
        d.observe(5, 0, 1)
        with self.assertRaises(ValueError):
            d.observe(6, 1, 1)
        with self.assertRaises(ValueError):
            d.observe(5, 0, 2)
        with self.assertRaises(ValueError):
            d.inspected(5, 2, "invalid")

    def test_action_guard(self):
        d = ProgressMonitor(2)
        d.observe("r", 1, 2)
        self.assertEqual(d.observe("r", 2, 1).stagnant, 1)
        self.assertEqual(d.observe("r", 3, 2).action, "inspect")
        self.assertEqual(d.inspected("r", 4, "missing").action, "escalate")
        self.assertEqual(d.inspected("r", 5, "irreparable", may_repair=True).action, "escalate")
        self.assertEqual(d.inspected("r", 6, "missing", may_repair=True).action, "repair")
        with self.assertRaises(PermissionError):
            SimQueue([Task(1, True, False)]).call("repair")

    def test_basic(self):
        j = [Task(2, True, False)]
        spec = dict(budget=10, jobs=1, period=6, delay_threshold=3)
        self.assertEqual(run_queue(j, "progress", spec)[0]["goal"], 1)
        self.assertEqual(run_queue(j, "retry", spec)[0]["goal"], 0)

    def test_blockage(self):
        j = [Task(1, True, True)]
        spec = dict(budget=10, jobs=1, period=6, delay_threshold=3)
        self.assertEqual(run_queue(j, "progress", spec)[0]["status"], "escalated")


class Book(unittest.TestCase):
    def test_injections(self):
        for seed in (3, 5, 7, 11, 13):
            for kind in (
                "clean",
                "wrong_owner",
                "gap",
                "orphan",
                "balanced_duplicate",
                "bad_amount",
                "stale_after",
                "consistent_rewrite",
            ):
                item = ledger(dict(transfers=12), kind, seed)
                self.assertEqual(reconcile(*item).accepted, kind in ("clean", "consistent_rewrite"))

    def test_integer(self):
        with self.assertRaises(TypeError):
            reconcile(0, 0, [Event(1, "post", "r", "a", "k", 1.2, 0)])

    def test_missing_end(self):
        self.assertFalse(reconcile(0, 0, [Event(1, "request", "r", "a", "k", 9, 0)]).accepted)

    def test_interleaving(self):
        log = [
            Event(1, "request", "a", "source", "f", 3, 20),
            Event(2, "request", "b", "source", "f", 2, 20),
            Event(3, "post", "b", "source", "f", 2, 22),
            Event(4, "post", "a", "source", "f", 3, 25),
        ]
        self.assertTrue(reconcile(20, 25, log).accepted)

    def test_sign_test(self):
        limits = {"bootstrap_seed": 21, "replicates": 200}
        v = paired([{"a": {"p": 1}, "b": {"p": 0}}] * 4, "a", "b", "p", limits)
        self.assertEqual(v["paired_p"], 0.125)
        self.assertEqual(v["difference"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
