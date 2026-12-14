"""Freeze the earliest proposed relay on a past failure.
No game controls. Field identities are redacted before presenting observations.
"""

from basech import *
from journey import view, observed
from control_replay import hide
from terrain import Graph, Deck
from landing_choice import SpringLanding
from chapter import guard
from types import SimpleNamespace as T
from copy import deepcopy


def graph_case(n, i, serial):
    v = runs(n, False)[i]
    f = batch(n) / v["file"]
    assert v["status"] == "combat_timeout" and sha(f) == v["sha256"]
    z = v["regions"][-1]
    proxy = T(
        g=Graph(),
        motion=T(flight=T(call=None), reset_flight=lambda: None),
        started=z["start"],
        f=T(last_damage=-100),
        options=dict(step_spring=True),
    )
    module = SpringLanding()
    t = 0
    s = None
    with gzip.open(f, "rb") as g:
        for line in g:
            if line.startswith(b'{"kind":"frame"'):
                t += 1
                if t < z["start"]:
                    continue
                raw = json.loads(line)
                nxt = view(hide(raw["state"]))
                if not raw.get("transition") and s:
                    module.tick(s, nxt, t, raw)
                    if raw["dealt"]:
                        proxy.f.last_damage = t
                s = nxt
                proxy.g.trace(s, t)
                continue
            if not s or not line.startswith(b'{"kind":"decision"'):
                continue
            d = json.loads(line)
            proxy.g.update(s, t)
            goal = d.get("object") or next(
                (u for u in entities(s) if u["uid"] == d.get("slot")), None
            )
            vote = module.relay(observed(s), t, d, goal, proxy)
            if vote:
                guard(vote[0])
                print(t, vote, module.route)
                if module.route.get("side_launch"):
                    assert (
                        t - proxy.f.last_damage > 228
                        and module.route["high"].y > module.route["low"].y + 2.1
                    )
                else:
                    assert t - proxy.f.last_damage >= 84 and module.route["confirmed"]
                break
        else:
            raise AssertionError("shaft not detected")
    # Counterexample with no aligned upper shelf.
    old_nodes = proxy.g.nodes
    proxy.g.nodes = [p for p in old_nodes if p.y <= module.route["low"].y + 1.0]
    assert not list(module.lifts(proxy.g, t))
    proxy.g.nodes = old_nodes
    test = deepcopy(module)
    first = module.route["low"]
    second = module.route["high"]
    launch = s | dict(footX=first.center(), footY=first.y, vy=0.0, grounded=True)
    top = s | dict(footX=first.center(), footY=first.y + 0.32, vy=21.0, grounded=False)
    test.tick(launch, top, t + 1, dict(dealt=0, deaths=[]))
    phase = top | dict(
        vy=2.0,
        footY=second.y - 0.7,
        airJumpCount=0,
        rays=[10.0] * 16,
        enemyIds=[],
        enemyNames=[],
        enemyCount=0,
    )
    take = test.relay(phase, t + 34, d.copy(), goal, proxy)
    if module.route.get("side_launch"):
        assert take[1] == "launch_toward_deck" and take[0] in (1, 2)
    else:
        assert 3 <= take[0] <= 5 and take[1] == "relay_double"
    res = dict(
        source=v["sha256"],
        batch=n,
        index=i,
        withdrawn=t,
        earlier=d["nav"],
        proposal=vote,
        anchor=module.route,
        physical=tuple(module.anchors),
        synthetic_second=take,
        source_file=sha(BASE / "landing_choice.py"),
        claim="causal proposal only. Upper flight check is synthetic.",
    )
    out = LOG / "regression" / serial
    out.mkdir(exist_ok=False, parents=True)
    seal(out / "result.json", res)


if __name__ == "__main__":
    graph_case(sys.argv[1], int(sys.argv[2]), sys.argv[3])
