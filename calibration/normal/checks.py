"""Fast tests for normal-mode transfer. Never use replay outcomes as new trials."""

from basech import *
from terrain import Deck, Graph, Link, entities, sign, side
from inspectch import sample
from journey import view, Commerce
from disposition import Disposition
from frontier import Survey
from passage import Passage, intersects
from recess import Recess
from progress55 import Wave
from valuation import reserve_inventory
from types import SimpleNamespace as NS


def frames(n, i, start, at):
    src = batch(n) / f"{i:04d}.jsonl.gz"
    record = runs(n, False)[i]
    assert sha(src) == record["sha256"]
    with gzip.open(src, "rb") as f:
        t = 0
        d = {}
        for line in f:
            if line.startswith(b'{"kind":"frame"'):
                t += 1
                if t > at:
                    break
                if t >= start:
                    yield t, view(json.loads(line)["state"]), d
            elif line.startswith(b'{"kind":"decision"') and t >= start - 4:
                d = json.loads(line)


def at(n, i, start, time):
    g = Graph()
    for t, s, d in frames(n, i, start, time):
        g.trace(s, t)
        if t % 4 == time % 4:
            g.update(s, t)
    assert t == time
    g.update(s, t)
    return s, g, NS(g=g, motion=NS(reset_flight=lambda: None), started=start, f=NS(last_damage=0))


def geometry():
    s, g, a = at("n02", 1, 14343, 19271)
    z = Survey()
    target = dict(x=s["footX"] + 18.9, y=s["footY"] + 6.09, dx=18.9, dy=6.09, kind="gate")
    result = z.select(s, 19271, target, g.search(s["footX"], 19271), a)
    assert z.last_goal == "launch" and result[0].mode == "pad" and result[0].target > s["footX"]
    # Not enough room to launch.
    g.roof[16].add(round(result[0].target * 10))
    z = Survey()
    assert not z.select(s, 19271, target, g.search(s["footX"], 19271), a) or z.last_goal != "launch"
    s, g, a = at("n02", 2, 56862, 60710)
    target = min((q for q in entities(s) if q["kind"] == "DishMaid"), key=lambda q: abs(q["dx"]))
    p = Passage()
    step = p.choose(s, 60710, dict(task="fight"), target, a)
    assert step == (96, "descend_bypass"), step
    assert p.run["deck"] < s["footY"]
    assert (
        p.choose(s | dict(blocked=True), 60714, dict(task="fight"), target, a) == None
        and p.run is None
    )
    s, g, a = at("n02", 3, 15664, 19004)
    c = Recess()
    target = dict(x=s["footX"] + 9.88, y=s["footY"] + 7, dx=9.88, dy=7)
    assert c.act(s, 19004, target, dict(task="explore"), a) == (1, "walk_to_opening")
    assert c.act(s | dict(footX=c.step["lip"] + 0.51), 19012, target, dict(task="explore"), a) == (
        4,
        "rise_outward",
    )
    assert c.act(
        s | dict(footX=c.step["lip"] - 1, grounded=False, vy=3.0, airJumpCount=0),
        19028,
        target,
        dict(task="explore"),
        a,
    ) == (4, "rise_after_ceiling")
    assert not set(s) & {"seed", "route", "exitTypes", "chapter", "map", "node", "stage", "path"}
    print("PASS actual spring, wall, recess and observations")


def partitions():
    for x, y in ((0, 0), (-100, 11), (240, -16)):
        p = Deck(0 + x, 3 + x, 5 + y, 2)
        q = Deck(5 + x, 8 + x, 3 + y, 2)
        g = Graph()
        g.nodes = [p, q]
        assert not intersects(g, p, q)
        g.wall[(x + 4) * 10] = set(range((y + 2) * 10, (y + 8) * 10))
        assert intersects(g, p, q) and intersects(g, q, p)
        assert g.edge(p, q, 1 + x, 0) is None
        g.wall[(x + 4) * 10] = set(range((y + 6) * 10, (y + 8) * 10))
        assert not intersects(g, p, q)
    print("PASS translated partition and negative controls")


def fixture():
    p = Disposition()
    b = Wave()
    fired = False
    for t, s, d in frames("n02", 0, 23822, 24315):
        p.observe(s, t, t >= 24295)
        b.observe(s, t, t >= 24295)
        if p.ignored and b.kind == "engaged" and p.kind == "gate":
            fired = True
            assert s["enemyCount"] > 0
            p.observe(s | dict(cleared=False), t + 1, True)
            assert not p.ignored and p.kind == "engaged"
            break
    assert fired
    print("PASS retracted clear, hostile recovery")


def buying():
    market = dict(
        name="CollectorReroll/Collector/Reroll",
        active=True,
        interactive=True,
        category="CollectorReroll",
    )
    food = dict(name="AbilityBuffDisplay/Food/Meal", purchase="food")

    def product(label, x):
        return dict(name="DroppedGear/" + label + "/Object", purchase="item", y=0, x=x)

    weak = product("BrokenDagger", 0)
    pair = product("DimLightDarkQuartz", 2)
    q = Commerce(True)
    state = dict(hp=59, maxHp=100, items=["HatredStone"], gold=750)
    z = reserve_inventory(state, q, [weak, pair], [market], [(29, weak), (60, pair), (91, food)])
    assert z == [(60, pair)]
    assert reserve_inventory(
        state | dict(hp=26), q, [weak, pair], [market], [(60, pair), (91, food)]
    ) == [(91, food)]
    assert reserve_inventory(state, q, [weak], [market], [(29, weak)]) == []
    print("PASS low-HP food exception and last-slot protection")


def overlap():
    from intercept import Interceptor
    from landing_guard import exposure

    profile = read(CONF / "phasepriors.json")["profiles"]
    s, g, a = at("n02", 4, 46400, 46820)
    before = (1, "recover_footing", 0, False)
    assert exposure(s, 46820, dict(task="fight"), a, before, profile)[:2] == (
        3,
        "rise_over_overlap",
    )
    assert (
        exposure(s | dict(airJumpCount=1), 46820, dict(task="fight"), a, before, profile) == before
    )
    trial = next(s for t, s, d in frames("n02", 4, 57390, 57390))
    assert Interceptor().defend(trial, 57390, dict(base=9), None)[:3] == (7, "intercept_flash", 6)
    print("PASS coordinated landing and flash sweep")


def transfer():
    from control55 import observed
    from gap import candidate, rerank
    from aerial import Transfer
    from timing_guard import preserve
    from quint import marked
    from valuation import tag

    s, g, a = at("n04", 1, 28344, 32436)
    z = Survey()
    target = dict(x=15, y=16, kind="gate", dx=15 - s["footX"], dy=16 - s["footY"])
    path = z.select(observed(s), 32436, target, g.search(s["footX"], 32436), a)
    assert (
        z.last_goal == "ceiling_exit" and path[0].target < s["footX"] and path[0].dst.y > s["footY"]
    )
    s, g, a = at("n04", 2, 7195, 10203)
    target = entities(s)[0]
    z = Survey()
    path = z.select(observed(s), 10203, target, g.search(s["footX"], 10203), a)
    assert len(path) == 2 and path[-1].dst.inside(target["x"]) and z.last_goal == "measured_ascent"
    s, g, a = at("n05", 0, 57170, 58100)
    k = g.search(s["footX"], 58100)
    q = entities(s)[0]
    e = candidate(observed(s), 58100, q, g, k)
    assert e and e.dst.dx(s["footX"]) > 5.5
    assert not candidate(observed(s) | dict(dashReady=False), 58100, q, g, k)
    p = Transfer("skilled")
    p.launch(s, 58100, e, q, g)
    rerank(s, 58100, e, p)
    assert p.call["search"] and p.call["landing"] >= 0.8 and p.call["choice"] != p.call["prior"]
    s, g, a = at("n04", 0, 41200, 44279)
    a.stride = NS(protected=s["evasion"], used=44271)
    assert (
        preserve(
            observed(s),
            44279,
            dict(task="fight", proactive=[dict(eta=0)]),
            a,
            (9, "none", 0, False),
        )[0]
        == 0
    )
    assert (
        preserve(
            observed(s), 44279, dict(task="fight", proactive=[]), a, (9, "edge_brake", 0, False)
        )[0]
        == 9
    )
    s = next(frames("n02", 4, 49300, 49300))[1]
    offers = list(obj(s))
    assert [tag(v) for v in offers if marked(v, offers)] == ["Centauros"]
    assert not any(marked(v, []) for v in offers)
    print("PASS route priority, diagonal, evasion and vendor identity")


def brawlers():
    from control55 import observed
    from orbital import PersistentShot
    from intercept import Interceptor
    from duel import Duel, threats
    from journey import Whole
    from checks import frames

    s, g, a = at("n05", 2, 36350, 38748)
    a.seen = {q["uid"] for q in entities(s)}
    a.stride = NS(protected=False, heading=1)
    d = dict(task="fight")
    assert PersistentShot().choose(observed(s), 38748, d, a, (9, "none", 0, False))[:2] == (
        1,
        "volume_move",
    )
    assert len(d["lingering"]["shots"]) == 2
    assert (
        PersistentShot().choose(observed(s) | dict(orbs=[]), 38748, d, a, (9, "none", 0, False))[0]
        == 9
    )
    s = next(frames("n05", 3, 21016, 21016))[1]
    observed_s = observed(s)
    x = Whole("climbguard")
    x.envelope = "combat"
    assert x.defend(observed_s, 21016, dict(task="explore", base=1, return_ledge=dict(way=-1)))[
        0:2
    ] == (1, "preserve_lateral_launch")
    plan = {62104: "burst_cover", 65072: "rise_blast", 69712: "rise_low_pair"}
    for t, s, d in frames("n06", 0, 62100, 69712):
        if t not in plan:
            continue
        act = NS(stride=NS(used=62092, count=1, protected=s["evasion"]))
        assert Interceptor().defend(observed(s), t, dict(base=9), act)[1] == plan[t]
    t, s, d = next(frames("n05", 1, 87747, 87747))
    assert any(q["role"] == "rift" and q["eta"] <= 5 for q in threats(s, entities(s)))
    shadow = Duel().plan(s, t, x)
    assert shadow["code"] in (6, 7, 8) and shadow["interval"] == 2
    print("PASS projectile timing, resource arbitration and boss warning")


def observed_failures():
    from handoff import Clearing
    from control55 import observed
    from forecast_guard import Alert
    from intercept import Interceptor
    from valuation import tag
    from inspectch import sample

    a = NS(catalogue=set(read(CONF / "item-catalogue.json")["items"]))
    for i, action in ((1, "salvage"), (3, "gear")):
        last = runs("n06")[i]["frames"]
        # Need original disjoint object labels as they appeared in the client.
        state = next(frames("n06", i, last, last))[1]
        goal = Clearing().plan(state, last, a)
        assert goal["task"] == action and tag(goal["object"]) not in (
            "Alchemist",
            "EntSkul",
            "Troll",
        )
    props = Disposition()
    for t, s, d in frames("n06", 2, 32806, 34800):
        props.observe(s, t, False)
    assert (
        props.kind == "reward"
        and len(props.props) > 0
        and props.zero is None
        and props.confirmed_zero is None
    )
    # Removing the game clear or seeing attack motion revokes eligibility.
    q = list(s["enemyMotionClips"])
    q[0] = "AttackA"
    props.observe(s | dict(enemyMotionClips=q), t + 1, False)
    assert not props.props and props.kind == "engaged"
    c = Interceptor()
    for t, s, d in frames("n06", 1, 59907, 59952):
        if not t % 4:
            alerts = c.observe(observed(s), t)
    assert alerts and alerts[0][1] == "delayed_shot" and 3 <= alerts[0][0] <= 7
    g = Graph()
    agent = NS(g=g, stride=NS(heading=1, protected=False, in_contact={}))
    p = Alert("cast01")
    for t, s, d, e in sample("n07", 0, None):
        if t > 642:
            break
        if s["room"] != 2:
            continue
        g.trace(s, t)
        if d["t"] == t and d["task"] == "fight":
            g.update(s, t)
            agent.stride.protected = s["evasion"]
            old = (d["code"], d["defense"], d["eta"], d["impact"])
            v = p.choose(observed(s), t, d, agent, old)
            if t == 642:
                assert old[1] == "keep_landing" and v[1] == "forecast_air"
                p.triggered.clear()
                g.nodes = []
                assert p.choose(observed(s), t, d, agent, old) == old
                break
    assert t == 642
    print("PASS slot availability, props, off-clip delay and neural air guard")


if __name__ == "__main__":
    assert __debug__
    partitions()
    buying()
    overlap()
    fixture()
    geometry()
    transfer()
    brawlers()
    observed_failures()
