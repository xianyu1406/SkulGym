"""Run from the 复用 directory using python -B examples.py."""

from fieldkit import shortest_path, FailureMemory, ProgressMonitor, Event, reconcile


def main():
    g = {"s": [("x", 1), ("y", 2)], "x": [("s", 1), ("g", 1)], "y": [("g", 1)], "g": []}
    memo = FailureMemory("permanent")
    before = shortest_path(g, "s", "g", memo.blocked(0))
    memo.fail("x", "g", 1)
    after = shortest_path(g, "x", "g", memo.blocked(2))
    assert before.path == ("s", "x", "g") and after.path == ("x", "s", "y", "g")
    print("route", before.path, after.path)
    monitor = ProgressMonitor(3)
    steps = [monitor.observe("job", i, 0).action for i in range(3)]
    safe = monitor.inspected("job", 3, "missing", may_repair=False)
    assert steps == ["advance", "advance", "inspect"] and safe.action == "escalate"
    print("progress", steps, safe.action)
    r = [
        Event(1, "request", "key", "team", "token", 5, 10),
        Event(2, "post", "key", "team", "token", 5, 15),
        Event(3, "request", "key", "team", "token", 2, 15),
        Event(4, "post", "key", "team", "token", 2, 17),
    ]
    assert reconcile(10, 17, r, "net").accepted
    result = reconcile(10, 17, r)
    assert not result.accepted
    print("ledger", result.issues)


if __name__ == "__main__":
    main()
