"""Small, deterministic actuator and sensor regressions for headless campaigns."""

import unittest
from types import SimpleNamespace
from chapter import guard
from hazard_receipts import sibling_shot
from shaft import Hatch
from types import SimpleNamespace as Fixture
from duel import threats, low_front
from pressure import Pressure
from shelf_price import ShelfPrices, shown_price
from terrain import entities
from journey import cmd
from danger_floor import FloorWatch
from mechanisms import project
from disc_path import paths, DiscSearch, load
from intervals import Hazards
from salvo import Volley, exit_direction
from loadout import Build
from exchange import PendingSwap, selected, next_move
from swap_proof import SwapProof, indicated


def actor(**updates):
    return (
        dict(
            footX=0.0,
            footY=0.0,
            blocked=False,
            dialogue=False,
            motionClip="",
            vx=0.0,
            vy=0.0,
            dashReady=True,
            grounded=True,
            airJumpCount=0,
            rays=[9.0] * 12 + [0.46] * 4,
            playerId=18,
            facing=1,
            orbs=[],
            items=[],
            gold=1100,
            hp=63,
            maxHp=100,
            shield=0,
        )
        | updates
    )


def graphic(role, name, phase=None):
    return dict(
        id=105, role=role, label=name, left=-1.0, right=1.0, bottom=-1.0, top=1.0, phase=phase
    )


empty = dict(ledger=dict(contacts=[]))


class SensorChecks(unittest.TestCase):
    def test_barrier_access(self):
        from terrain import Deck, Graph
        from barrier_routes import alternate_level, sealed_direction, via_opening

        for at, k, h in ((5.0, 1, 0.0), (-33.0, -1, 5.0), (61.0, 1, -14.0)):
            g = Graph()
            col = round(at * 10)
            g.wall[col] = set(range(round(h * 10), round(h * 10 + 101), 2))
            g.roof[round(h * 10)] = {col - k * i for i in range(0, 95, 2)}
            deck = Deck(*sorted((at - 1.57 * k, at - 14 * k)), h + 9.0, 1)

            def surface(y):
                return Deck(at + 2 * k - 0.62, at + 2 * k + 0.62, h + y, 4)

            route = dict(low=surface(-2.6), high=surface(4.75), confirmed=True)
            a = Fixture(
                g=g, defer={}, spring=Fixture(route=None, lifts=lambda g, t: iter((route,)))
            )
            q = dict(
                x=at - k * 4, y=h + 3.0, dx=-k, dy=6.0, uid=11, hp=60.0, maxhp=80.0, immune=False
            )
            high = q | dict(uid=21, x=at - k * 14, y=h + 9.0, dx=-11 * k, dy=12.0)

            def focus(s, foes):
                return alternate_level(
                    a, s, 55, foes, (0, [dict(value=-j * 100) for j in range(len(foes))])
                )[0]

            s = actor(footX=at - k * 3, footY=h - 3.0)
            self.assertEqual(focus(s, [q, high]), 1)
            self.assertTrue(sealed_direction(g, deck, k, q["x"], q["y"]))
            self.assertFalse(sealed_direction(g, deck, -k, q["x"], q["y"]))
            self.assertGreater(via_opening(a, s, 55, q)["y"], h + 10)
            self.assertEqual(focus(s, [q, high, q | dict(y=h - 3, dy=0, uid=90)]), 0)
            self.assertEqual(focus(s, [q, high | dict(immune=True)]), 0)
            self.assertEqual(focus(s | dict(footY=h + 9), [q | dict(dy=-6), high | dict(dy=0)]), 1)
            g.wall[col] = {u for u in g.wall[col] if abs(u - 10 * h - 35) > 12}
            self.assertFalse(sealed_direction(g, deck, k, q["x"], q["y"]))
            self.assertEqual(focus(s, [q, high]), 0)
            self.assertIsNone(via_opening(a, s, 55, q))

    def test_rising_packet(self):
        from jet_filter import assess
        from terrain import Deck

        emitter = dict(
            id=71, src=4, name="FlameFlowerProjectile(Clone)", x=0.20, y=-0.88, vx=0.0, vy=1 / 6
        )
        s = actor(orbs=[emitter], motionClip="Dash", grounded=False, footY=0.02)
        a = Fixture(
            stride=Fixture(used=0, heading=1, protected=False), g=Fixture(nodes=[Deck(-3, 4, 0, 1)])
        )
        prior = (0, "through_wave", 1, True)
        meta = {}
        vote = assess(s, 14, meta, a, prior)
        self.assertEqual(vote[0], 8)
        self.assertTrue(meta["jet"]["second"])
        self.assertEqual(meta["jet"]["hazards"], [71])
        a.stride.protected = True
        self.assertIsNone(assess(s, 5, {}, a, prior))
        self.assertIsNone(assess(s, 14, dict(committed_drop=True), a, prior))
        self.assertIsNone(assess(s | dict(dashReady=False), 14, {}, a, prior))
        self.assertIsNone(assess(s | dict(orbs=[emitter | dict(src=18)]), 14, {}, a, prior))
        a.g.nodes = []
        self.assertIsNone(assess(s, 14, {}, a, prior))

    def test_visible_accelerating(self):
        from projected_cast import direct, exposure, avoid
        from terrain import Deck

        q = dict(
            id=6,
            src=501,
            name="CaerleonLowClassWizardProjectile(Clone)",
            x=-1.3,
            y=0.45,
            vx=0.11,
            vy=0.0,
        )
        w = actor(orbs=[q, q | dict(id=8, src=18), q | dict(id=12, vx=0)])
        self.assertFalse(list(direct(w)))
        arcs = list(direct(w, True))
        self.assertEqual(len(arcs), 1)
        self.assertEqual(arcs[0][0], 6)
        self.assertGreater(arcs[0][-1][11], 12.0)
        self.assertLess(exposure(w, arcs, "drift", 0, 24, False)[1], 12)
        d0 = Fixture(
            g=Fixture(nodes=[], price=lambda x, y, t: 0, current=None),
            envelope="combat",
            options={"accelerating_cast": True},
            surface_monitor=None,
            stride=Fixture(heading=1, used=-80, protected=False),
        )
        a = w | dict(grounded=False, vy=0.0)
        prior = (0, "wait", 0, False)
        self.assertEqual(avoid(a, 60, dict(task="fight"), d0, prior), prior)
        d0.g.nodes = [Deck(-5, 5, -0.4, 1)]
        proposal = avoid(a, 60, dict(task="fight"), d0, prior)
        self.assertTrue(proposal[3])
        for key in ("committed_drop", "crossing", "spring_transfer"):
            self.assertEqual(avoid(a, 60, {"task": "fight", key: True}, d0, prior), prior)

    def test_tile_base(self):
        from danger_floor import decode

        self.assertEqual(
            decode(graphic("points", "CarpetSpikeTrap(Clone)/Idle_1")), ("ambiguous", None)
        )
        self.assertEqual(decode(graphic("points", "Body/Idle_1")), ("tile", -1))
        self.assertEqual(decode(graphic("points", "Body/Attack_7")), ("tile", 7))
        self.assertEqual(decode(graphic("points", "ThornTrap/Idle_0")), ("points", None))

    def test_fire_after_contact(self):
        hit = dict(uid=3, move=4, channel="Projectile", shot=0)
        strike = dict(kind="health", src=3, dst=18, move=4, shot=0, unity=15)
        fire = dict(kind="fire", src=3, move=4, shot=50, unity=15, key="Example")
        q = actor(events=[strike, fire], orbs=[dict(name="Example(Clone)", id=50, src=3)])
        self.assertEqual(sibling_shot(q, hit), 50)
        self.assertIsNone(sibling_shot(q | dict(events=[strike, fire, fire]), hit))
        self.assertIsNone(sibling_shot(q | dict(events=[strike, fire | dict(unity=16)]), hit))
        self.assertIsNone(sibling_shot(q, hit | dict(shot=99)))
        self.assertIsNone(sibling_shot(q | dict(orbs=[]), hit))

    def test_flight_release(self):
        a = Fixture(
            g=Fixture(pending=None),
            motion=Fixture(flight=Fixture(call=None), reset_flight=lambda: None),
        )
        q = actor(
            footY=-2.0,
            vy=-8.0,
            grounded=False,
            enemyIds=[],
            enemies=[],
            enemyNames=[],
            enemyMotionClips=[],
        )
        h = Hatch()
        h.active = dict(y=0.0, target=0.0, key=(2, 3), drop=1)
        q["rays"][12] = 1.4
        self.assertIsNone(h.in_flight(q, 11, {}, a))
        q["rays"][12] = 8.0
        self.assertEqual(h.in_flight(q, 12, {}, a), (0, "finish_shaft"))
        q["rays"][12] = 0.71
        self.assertEqual(h.in_flight(q, 30, {}, a), (0, "finish_shaft"))
        q["grounded"] = True
        self.assertIsNone(h.in_flight(q, 31, {}, a))
        self.assertIsNone(h.active)

    def test_distinct_lifts(self):
        a = dict(
            kind="AwakenLeiana",
            uid=72,
            dx=1.0,
            dy=0.12,
            age=0.50,
            face=1,
            immune=False,
            clip="RisingPierce",
        )
        self.assertEqual(threats(actor(), [a], True, True)[0]["eta"], 9)
        self.assertFalse(threats(actor(), [a | dict(age=None)], True, True))
        self.assertFalse(threats(actor(), [a | dict(kind="LeianaLongHair")], True, True))

    def test_visible(self):
        marks = [
            graphic("points", "Graphic/JagamonsThorn"),
            graphic("points", "Body/Attack_1"),
            graphic("cloud", "EffectPoolInstance(Clone)/PoisonFlower_Attack_6"),
            graphic("cloud", "Body/Idle_3"),
            graphic("trap", "Body/Archer_Trap"),
            graphic("points", "ThornTrap (2)/Idle_1"),
        ]
        v = project(dict(mechanismSeen=9, visibleMechanisms=marks))
        self.assertTrue(v["available"])
        self.assertEqual(
            [m["role"] for m in v["marks"]], ["tile", "ambiguous", "ambiguous", "snare", "points"]
        )
        self.assertEqual(v["marks"][0]["phase"], 1)
        self.assertFalse(project(dict(mechanismSeen=2, mechanismReadFailed=True))["available"])
        self.assertNotIn("label", v["marks"][0])

    def test_release_gap(self):
        f = FloorWatch()
        q = actor(scene_surfaces=dict(available=True, marks=[graphic("tile", "", 0)]))
        f.observe(q, 1, empty)
        f.observe(q, 5, empty)
        q["scene_surfaces"]["marks"][0]["phase"] = 1
        f.observe(q, 9, empty)
        self.assertEqual(f.warnings(q, 9, 9)[0][:2], (10, "tile"))
        f.observe(actor(), 14, empty)
        self.assertTrue(f.warnings(q, 14, 9))
        q["scene_surfaces"]["marks"][0]["phase"] = -1
        f.observe(q, 17, empty)
        self.assertFalse(f.warnings(q, 17, 9))

    def test_sustained_safeguard(self):
        p = FloorWatch(True)
        q = actor(footY=0.91, scene_surfaces=dict(available=True, marks=[graphic("tile", "", 7)]))
        p.observe(q, 55, empty)
        stand = p.warnings(q, 55, 0)
        self.assertFalse(stand)
        a = Fixture(stride=Fixture(protected=False))
        self.assertEqual(p.choose(q, 55, {}, a, (96, "drop", 0, False))[1], "defer_unsafe_drop")
        q["scene_surfaces"]["marks"][0]["phase"] = -1
        p.observe(q, 59, empty)
        self.assertIsNone(p.choose(q, 59, {}, a, (96, "drop", 0, False)))

    def test_floor_and_ceiling(self):
        f = FloorWatch()
        q = actor(
            scene_surfaces=dict(available=True, marks=[graphic("points", "")]),
            grounded=False,
            footY=2.2,
            vy=-8.0,
        )
        q["rays"][12] = 2.66
        f.observe(q, 10, empty)
        self.assertTrue(f.warnings(q, 11, 1))
        high = q | dict(footY=-1.32, vy=7.0)
        self.assertFalse(f.warnings(high, 11, 2))
        p = q.copy()
        p["rays"] = q["rays"].copy()
        p["rays"][12] = 0.46
        self.assertFalse(f.warnings(p, 11, 2))

    def test_rain(self):
        p = actor()
        p["rays"][0] = 2.0
        self.assertEqual(exit_direction(p, 0), -1)
        p["rays"][8] = 1.0
        p["rays"][0] = 9.0
        self.assertEqual(exit_direction(p, 0), 1)
        ctl = Volley()
        ctl.start(p, 0, 1, 0.0)
        self.assertEqual(ctl.evade(p, 1, {}, [])[0], 8)
        ctl.floor[22] = (2, 0.85, 0.1)
        q = ctl.snares(p, 3, {}, (2, "explore", 0, False))
        self.assertEqual((q[0], q[1]), (5, "vault_snare"))

    def test_returning(self):
        k = next(iter(load()))
        rate = load()[k]["initial"]
        orb = dict(id=1, src=12, name=k + "(Clone)", x=-2.72, y=0.4, vx=rate, vy=0)
        p = actor(orbs=[orb], dashReady=False)
        v = Hazards()
        v.tick(p, 0, empty["ledger"])
        raw = paths(v.tracks, v.gaps, 0)
        self.assertTrue(raw[0][-1])
        aid = SimpleNamespace(
            g=SimpleNamespace(current=None),
            stride=SimpleNamespace(used=-100, protected=False, heading=1),
        )
        d = dict(base=2)
        q = DiscSearch().choose(p, 0, d, aid, v, [])
        self.assertIsNotNone(q)
        self.assertLessEqual(q[0], 5)
        guard(q[0])
        # A just-recorded contact cannot suppress the next possible one.
        v.gaps[1] = 0
        self.assertEqual(paths(v.tracks, v.gaps, 2)[0][2], 4)
        v.tick(actor(), 1, empty["ledger"])
        self.assertFalse(v.tracks)


class TriageChecks(unittest.TestCase):
    def setup_arena(self):
        q = actor(
            x=0.0,
            y=0.0,
            enemyIds=[71, 44, 8],
            enemyNames=["Unspecified"] * 3,
            enemyMotionClips=["AttackA_Ready", "Attack1", ""],
        )
        q["enemies"] = []
        for dx, dy in ((6.0, 0.0), (1.0, 2.1), (-0.4, 0.0)):
            q["enemies"] += [dx, dy, 0.0, 0.0, 520.0, 600.0, -1.0, 0.0, 1.0, 2.0, 0.4, 0, 0]
        return q

    def test_strike_at_apex_of_descent(self):
        from air_window import before_landing

        q = self.setup_arena()
        q.update(grounded=False, vy=-12.0)
        q["enemies"][26] = 0.45
        q["enemies"][27] = -1.6
        q["rays"][12] = 2.06
        plan = dict(task="fight", slot=8, nav="approach_landing", base=2)
        out = before_landing(q, plan)
        self.assertTrue(9 <= out[0] <= 11)
        self.assertTrue(plan["swing_window"]["main"])
        self.assertIsNone(before_landing(q, plan | dict(committed_drop=True)))
        self.assertIsNone(before_landing(q | dict(vy=3.0), plan))
        q["rays"][12] = 0.71
        self.assertIsNone(before_landing(q, plan))

    def test_reach_interrupt(self):
        from advance import Corridor
        from terrain import Deck

        agent = Fixture(options={"release_recovery": True}, g=Fixture(current=Deck(-3, 4, 0, 1)))
        blocked = Corridor(agent)
        blocked.until = 235
        q = self.setup_arena()
        plan = dict(task="fight", slot=8, nav="melee", base=9)
        out = blocked.redirect(q, 25, plan)
        self.assertEqual(out["nav"], "melee")
        self.assertEqual(out["ended_recovery"], "in_reach")
        self.assertEqual(blocked.until, 0)
        self.assertEqual(blocked.last_stable, 25)
        q["enemies"][27] = 2.4
        agent.upgrade = False
        block = Corridor(agent)
        p = block.redirect(q, 26, dict(task="fight", slot=8, nav="setup", base=1))
        self.assertNotIn("ended_recovery", p)

    def test_dead_enemy_is_still_a_hazard(self):
        from aftershock import Aftershock
        from terrain import Deck

        a = Aftershock()
        q = self.setup_arena()
        q["enemyNames"][2] = "DarkOgre"
        after = q | dict(
            events=[dict(kind="death", src=8, dead=True)],
            enemyIds=[],
            enemyNames=[],
            enemyMotionClips=[],
            enemies=[],
        )
        a.observe(q, after, 21)
        self.assertEqual(a.zones[8]["due"], 88)
        who = Fixture(
            stride=Fixture(protected=False, heading=1, used=-80),
            g=Fixture(nodes=[Deck(-8, 8, 0, 1)], price=lambda *args: 0),
        )
        vote = a.avoid(after, 82, {}, who, (9, "none", 0, False))
        self.assertEqual(vote[0], 8)
        self.assertIsNone(a.avoid(after, 82, {}, who, (98, "interact", 0, False)))
        a.observe(after, after | dict(events=[]), 91)
        self.assertFalse(a.zones)
        a.observe(q, after | dict(events=[]), 98)
        self.assertFalse(a.zones)

    def test_echo_clock(self):
        from caster_echo import Echo

        for duration in (120.0, 300.0):
            q = self.setup_arena()
            q["enemies"][0] = 16.0
            q["enemyMotionClips"][0] = "Attack4(re)"
            echo = Echo()
            for tick in range(30):
                q["enemies"][10] = (tick + 1) / duration
                echo.observe(q, tick)
            warning = echo.warnings(q, 29)
            if duration == 120:
                self.assertEqual(warning[0]["due"], 6)
                self.assertFalse(echo.warnings(q | dict(footX=4.0), 29))
            else:
                self.assertFalse(warning)

    def test_mobile_estimate(self):
        from moving_field import MovingField

        m = MovingField()
        sample = graphic("environment", "Body/EnergyBomb_7") | dict(
            left=-1.35, right=3.35, bottom=-1.35, top=3.35
        )

        def observe_mark(h, d):
            obs = project(
                dict(
                    mechanismSeen=1,
                    visibleMechanisms=[sample | dict(left=-1.35 + d, right=3.35 + d)],
                )
            )
            m.observe(actor(scene_surfaces=obs), h)

        observe_mark(4, 0.0)
        observe_mark(8, 0.132)
        self.assertAlmostEqual(m.objects[105]["v"], 0.033)
        self.assertEqual(m.warnings(actor(), 8, 0)[0]["eta"], 0)
        m.observe(actor(), 18)
        self.assertFalse(m.objects)
        self.assertEqual(
            project(dict(mechanismSeen=1, visibleMechanisms=[sample | dict(label="Body/Idle_1")]))[
                "marks"
            ],
            [],
        )

    def test_telegraphed_landing(self):
        from impact_field import Impacts

        c = Impacts()
        q = self.setup_arena()
        q["enemyMotionClips"][0] = "Stamping_Jump"
        q["enemies"][0] = 1.3
        q["enemies"][1] = 3.4
        q["enemies"][10] = 0.20
        a = c.warnings(q, 50)
        self.assertEqual((a[0]["role"], a[0]["eta"]), ("stomp", 5))
        q["enemies"][0] = 12.8
        self.assertFalse(c.warnings(q, 50))
        q["enemies"][0] = 0.8
        q["enemyMotionClips"][0] = "Earthquake2_Ready"
        q["enemies"][1] = 0
        q["enemies"][10] = 0.83
        self.assertEqual(c.warnings(q, 75)[0]["eta"], 10)
        q["enemyMotionClips"][0] = "Tackle_Ready"
        q["enemies"][0] = 4.0
        q["enemies"][10] = 1.0
        self.assertEqual(c.warnings(q, 85)[0]["role"], "charge")
        q["enemies"][6] = 1
        self.assertFalse(c.warnings(q, 86))

    def test_impact_series(self):
        from impact_field import Impacts
        from terrain import Deck

        c = Impacts()
        q = self.setup_arena()
        q["enemyNames"] = ["DarkGolem", "Other", "Other"]
        q["enemyMotionClips"][0] = "Attack2"
        q["enemies"][0] = 8.0
        q["enemies"][10] = 39 / 72
        self.assertEqual(c.warnings(q, 0)[0]["eta"], 6)
        who = Fixture(
            stride=Fixture(heading=1, used=-100, protected=False),
            g=Fixture(nodes=[Deck(-6, 10, 0, 1)]),
        )
        self.assertEqual(c.decide(q, 0, dict(task="fight"), who, (9, "none", 0, False))[0], 8)
        q["enemies"][6] = 1
        self.assertFalse(c.warnings(q, 1))
        q["enemies"][6] = -1
        q["enemyMotionClips"][0] = "Attack1(Ready)"
        q["enemies"][0] = 2.0
        q["enemies"][10] = 0.85
        self.assertEqual(c.warnings(q, 1)[0]["role"], "rush")
        q["enemies"][10] = None
        self.assertFalse(c.warnings(q, 1))
        q["enemyMotionClips"][0] = "Attack3"
        q["enemies"][0] = 11.0
        for j in range(54):
            q["enemies"][10] = (j + 1) / 60
            c.observe(q, q, j)
        self.assertEqual(c.warnings(q, 53)[0]["role"], "marked")
        self.assertFalse(c.warnings(q | dict(footX=2.5), 53))
        q["enemyMotionClips"][0] = ""
        c.observe(q, q, 54)
        self.assertFalse(c.anchor)

    def test_weave_windows(self):
        from weave import weave

        q = self.setup_arena()
        q["enemies"][0] = 0.26
        d = dict(base=13, task="fight", slot=71)
        for clip, first, after in [("AttackA", 0.315, 0.42), ("AttackB", 0.18, 0.24)]:
            before = q | dict(motionClip=clip, motionTime=first)
            later = q | dict(motionClip=clip, motionTime=after)
            self.assertEqual(weave(before, d, True)[0], 0)
            self.assertIsNone(weave(later, d, True))
            self.assertEqual(weave(later, d | dict(base=9), True)[0], 14)
            self.assertIsNone(weave(later, d | dict(base=9), False))
            self.assertIsNone(weave(later, d | dict(base=8), True))
            self.assertIsNone(weave(later | dict(motionTime=None), d, True))
        q["enemies"][0] = -0.5
        self.assertIsNone(weave(q, d | dict(base=9), True))

    def test_stationary_chant(self):
        from ground_chant import Chant

        q = self.setup_arena()
        q["enemyMotionClips"][0] = "Casting"
        q["enemies"][0] = 0.64
        q["enemies"][10] = 0.0
        for duration in (60, 240):
            c = Chant()
            old = q
            for tick in range(1, 50):
                raw = q["enemies"][:]
                raw[10] = tick / duration
                new = q | dict(enemies=raw)
                c.observe(old, new, tick)
                old = new
            d = dict(task="fight", slot=71)
            action = c.propose(old, 49, d, (9, "none", 0, False))
            if duration == 240:
                self.assertFalse(action)
                self.assertFalse(c.fields)
                continue
            self.assertTrue(3 <= action[0] <= 5)
            self.assertIsNone(c.propose(old, 49, d, (7, "avoid", 2, True)))
            far = q | dict(footX=6.9, enemyMotionClips=["Teleport_Out", "Attack1", ""])
            c.observe(old, far, 65)
            self.assertEqual(next(iter(c.fields.values()))["x"], 0)
            self.assertIsNone(c.propose(far, 65, d, (9, "none", 0, False)))
            c.observe(far, far, 349)
            self.assertFalse(c.fields)
        c = Chant()
        c.observe(q, q, 1)
        c.observe(q, q | dict(enemyMotionClips=["Hit", "Attack1", ""]), 2)
        self.assertFalse(c.fields)

    def test_prioritize_observed_support(self):
        p = Pressure()
        q = self.setup_arena()
        p.observe(q, q, 0, {})
        other = q | dict(enemyMotionClips=["Teleport_Out", "Attack1", ""])
        p.observe(q, other, 1, {})
        self.assertTrue(p.medical(71))
        for order in ((0, 1, 2), (2, 0, 1), (2, 1, 0)):
            pool = [entities(other)[i] for i in order]
            j, choices = p.pick(other, 2, pool, (0, [{"value": 0} for a in pool]), 8)
            self.assertEqual(pool[j]["uid"], 71)
            self.assertTrue(choices[j]["support"])
        # The remembered instance is gone. Re-evaluate the living pool.
        leftover = entities(other)[1:]
        j, _ = p.pick(other, 4, leftover, (1, [{"value": 0}, {"value": 0}]), 71)
        self.assertNotEqual(leftover[j]["uid"], 71)
        self.assertFalse(p.pursuit)

    def test_hover_visible_pressure(self):
        p = Pressure()
        q = self.setup_arena()
        for t in range(49):
            p.observe(q, q, t, {})
        pool = entities(q)[1:2]
        p.pick(q, 50, pool, (0, [dict(value=0.0)]), None)
        plan = dict(task="fight", base=1, slot=44)
        who = Fixture(shot_ready=False, loose=True)
        self.assertEqual(p.propose(q, 50, plan, who)[1], "rise_to_caster")
        airborne = q | dict(grounded=False, vy=3.4)
        airborne["enemies"] = q["enemies"][:]
        airborne["enemies"][14] = 0.3
        self.assertEqual(p.propose(airborne, 60, plan, who)[1], "air_connect")
        self.assertIsNone(p.propose(airborne | dict(motionClip="Dash"), 62, plan, who))

    def test_low_wave_ownership(self):
        p = actor(
            orbs=[dict(name="Dark Golden Meteor(Clone)", src=96, x=-2.1, y=0.1, vx=0.13, vy=0)]
        )
        self.assertIsNone(low_front(p, [dict(uid=93)]))
        self.assertLess(low_front(p, [dict(uid=96)])["eta"], 6)
        p["orbs"][0]["vx"] = -0.13
        self.assertIsNone(low_front(p, [dict(uid=96)]))


class BuyChecks(unittest.TestCase):
    def test_price_stale_or_ambiguous(self):
        shop = ShelfPrices()
        raw = actor(
            x=2.0,
            y=0.0,
            objectNames=["DroppedGear/Trial/Drop"],
            objects=[4.0, 1.0, 1.0, 1.0, 0.0, 0.0],
            priceScan=True,
            priceFault=False,
            priceAmounts=[499],
            pricePoints=[5.9, -0.64, 2],
        )
        item = dict(
            name=raw["objectNames"][0],
            category="DroppedGear",
            active=True,
            interactive=True,
            x=6.0,
            y=1.0,
        )
        self.assertIsNone(shown_price((6.0, -0.7, 499), [item, item]))
        shop.update(raw, 12)
        self.assertIsNone(shop.match(item, 12))
        shop.update(raw, 24)
        self.assertEqual(shop.match(item, 25)["price"], 499)
        self.assertIsNone(shop.match(item | dict(x=8.0), 25))
        self.assertIsNone(shop.match(item, 500))
        shop.forget(31)
        self.assertIsNone(shop.match(item, 32))
        shop.update(raw | dict(priceFault=True), 36)
        self.assertIsNone(shop.match(item, 36))

    def test_swap_receipt(self):
        old = actor(
            items=["i" + str(x) for x in range(9)],
            room=3,
            map="observed",
            chapter="hero",
            essence="",
            objects=[0, 1, 1, 1, 1, 0],
            objectNames=["DroppedGear/New/Dropped"],
            held=0,
            pressed=0,
        )
        opening = old | dict(held=2048, pressed=2048, blocked=True)
        menu = opening | dict(
            menuGraphics=["Inventory/Slot|" + q for q in old["items"]] + ["Inventory/Select|"],
            menuPoints=[v for j in range(9) for v in (25 * j, 120)] + [100, 120],
        )
        self.assertEqual(indicated(menu), "i4")
        receipt = menu | dict(
            held=4096,
            pressed=4096,
            items=["New"] + [q for q in old["items"] if q != "i4"],
            gold=578,
        )
        for negative in (
            "",
            "ambiguous",
            "cancelled",
            "no_edge",
            "wrong_item",
            "without_offer",
            "partial_ui",
        ):
            m = SwapProof()
            x = menu.copy()
            if negative != "without_offer":
                m.tick(1, old, opening, 2048)
            if negative == "ambiguous":
                x["menuPoints"] = menu["menuPoints"][:-2] + [112.5, 120]
            if negative == "partial_ui":
                x["menuGraphics"] = menu["menuGraphics"][1:]
            if negative == "cancelled":
                m.tick(4, menu, menu | dict(held=8192, pressed=8192), 8192)
            m.tick(8, x, receipt if negative != "no_edge" else receipt | dict(pressed=0), 4096)
            result = m.confirm(
                8, x, receipt, ["New"], ["i4" if negative != "wrong_item" else "i1"], 522
            )
            self.assertEqual(bool(result), not negative, negative)

    def test_recovery_vs_food(self):
        b = Build()
        q = actor(items=["DeterminationOfKnight", "BasicCarleonArmor"], hp=33)
        self.assertTrue(b.resilient_pair(q, "DimLightDarkQuartz"))
        self.assertFalse(b.resilient_pair(q | dict(hp=10), "DimLightDarkQuartz"))
        self.assertFalse(b.resilient_pair(q, "BerserkersGlove"))
        self.assertFalse(b.resilient_pair(q | dict(items=[]), "DimLightDarkQuartz"))

    def test_offer_readout(self):
        from offer_readout import parse, Catalogue

        key = "DroppedGear/Observed/Dropped"
        stream = actor(
            x=1.0,
            y=0.0,
            objects=[0.2, 0.4, 1, 1, 1, 0],
            objectNames=[key],
            offerPopup=key,
            offerText=[
                "Name 1|要塞",
                "Name 2|复仇",
                "Text (TMP)|实测物品",
                "Text|购买 ( 1,220 )",
                "Description|物理攻击力增加50%。 力量型小骨的最大体力增加30。 暴击时，魔法攻击力增加55%，持续4秒。",
            ],
        )
        name, v, price = parse(stream)
        dynamic = stream | dict(
            offerText=stream["offerText"][:-1]
            + ["Description|物理攻击力和魔法攻击力增加30%。 最大体力增加20。 该物品随机获得刻印。"]
        )
        _, variable, _ = parse(dynamic)
        self.assertFalse(variable["groups"])
        self.assertTrue(variable["variable"])
        self.assertEqual(variable["stats"], dict(physical=30, magic=30, vitality=20))
        proportional = stream | dict(
            offerText=stream["offerText"][:-1]
            + ["Description|每10体力上限，物理攻击力增加4%。（最多增加120%）"]
        )
        self.assertEqual(parse(proportional)[1]["stats"]["phys_limit"], 120)

        self.assertEqual(price, 1220)
        self.assertEqual(v["stats"], dict(physical=50))
        self.assertEqual(v["groups"], ["fortress", "revenge"])
        book = Build(True)
        book.cards = Catalogue()
        book.cards.observe(stream, 12)
        self.assertNotIn(name, book.cards.items)
        book.cards.observe(stream, 16)
        self.assertIn(name, book.family("revenge"))
        baseline = book.offer(name, actor(items=["DimLightDarkQuartz"]))
        self.assertGreater(baseline["components"]["combination"], 45.0)
        self.assertGreater(baseline["components"]["attack"], 10.0)
        self.assertIsNone(parse(stream | dict(objects=[0, 0, 1, 1, 0, 0])))
        self.assertIsNone(parse(stream | dict(offerTextFault=True)))
        self.assertIsNone(
            parse(stream | dict(offerText=["Name 1|瞬步", "Name 2|总结攻击", "Text (TMP)|头骨"]))
        )
        self.assertIsNone(
            parse(stream | dict(offerText=stream["offerText"] + ["EssenceActiveDesc|效果"]))
        )
        self.assertEqual(
            parse(stream | dict(offerText=stream["offerText"] + ["Rarity|高"])), parse(stream)
        )
        switched = stream | dict(offerText=["Name 1|魔导工具", *stream["offerText"][1:]])
        book.cards.observe(switched, 20)
        book.cards.observe(switched, 24)
        self.assertIn(name, book.cards.uncertain)
        self.assertNotIn(name, book.cards.items)

    def test_offensive_opportunity(self):
        from valuation import safe_offer
        from types import SimpleNamespace as T

        b = Build(True, "goods02", True)
        bag = [
            "DeterminationOfKnight",
            "BasicCarleonArmor",
            "DimLightDarkQuartz",
            "GiantAxe",
            "TheRing",
            "DeathShadowSpirit",
            "ResentmentStone",
            "PrincesBox",
        ]
        sample = actor(items=bag, hp=189, maxHp=225)
        self.assertGreater(
            b.offer("Afterimage", sample)["gain"], b.offer("GoldenIncenseBurner", sample)["gain"]
        )
        full = sample | dict(items=bag + ["Afterimage"], gold=1630, hp=225)
        rack = dict(name="DroppedGear/ExecutionAxe/Dropped", posted={"price": 1470})
        store = T(build=b, checkout=T(refused=set()))
        self.assertTrue(safe_offer(rack, full, store))
        self.assertEqual(b.offer("ExecutionAxe", full, 1470)["remove"], "DeathShadowSpirit")
        self.assertFalse(safe_offer(rack, full | dict(hp=65), store))
        self.assertFalse(safe_offer(rack, full | dict(gold=1469), store))
        self.assertFalse(
            safe_offer(rack | dict(name="DroppedGear/UnknownSkull/Dropped"), full, store)
        )

    def test_liquid_reserve(self):
        from valuation import reserve_inventory
        from collections import Counter

        shop = Fixture(
            scoring=True,
            build=Build(True),
            convert_reserve=True,
            tried=Counter(),
            sold=set(),
            last_refresh=None,
            refresh_count=0,
            free_ticks=84,
        )
        rack = [{}, {}, {}, {}]
        clerk = dict(category="CollectorReroll", active=True, interactive=True, name="Collector")
        q = actor(
            hp=93,
            items=[
                "DimLightDarkQuartz",
                "HatredStone",
                "TheRing",
                "DeathShadowSpirit",
                "GiantAxe",
                "Afterimage",
            ],
            gold=4000,
        )

        def offer(now, others=()):
            return reserve_inventory(now, shop, rack, [clerk], list(others))

        self.assertTrue(offer(q)[0][1]["reserve_roll"])
        self.assertFalse(offer(q | dict(gold=780)))
        self.assertFalse(offer(q | dict(hp=40)))
        self.assertEqual(offer(q, [(42, dict(purchase="food"))])[0][1]["purchase"], "food")
        shop.tried["Collector"] = 1
        self.assertFalse(offer(q))
        shop.tried.clear()
        shop.refresh_count = 1
        self.assertFalse(offer(q))

    def test_duplicate_or_incomplete(self):
        a = actor(items=["BasicCarleonSword", "OldCross"])
        a.update(
            menuGraphics=[
                "UI/Items/Slot|OldCross",
                "UI/Items/Slot|BasicCarleonSword",
                "UI/Items/Cursor|",
            ],
            menuPoints=[10.0, 10.0, 30.0, 10.0, 9.0, 11.0],
        )
        self.assertEqual(selected(a)[0], "OldCross")
        self.assertEqual(next_move(a, dict(remove="OldCross"))[0], 14096)
        self.assertEqual(next_move(a, dict(remove="BasicCarleonSword"))[0], 10002)
        self.assertIsNone(next_move(a | dict(menuReadFailure=True), dict(remove="OldCross"))[0])
        self.assertIsNone(selected(a | dict(menuPoints=a["menuPoints"][:-1]))[0])
        self.assertIsNone(selected(a | dict(menuPoints=a["menuPoints"][:-2] + [20.0, 10.0]))[0])

    def test_safety(self):
        q = actor(
            items=[
                "BasicCarleonArmor",
                "DimLightDarkQuartz",
                "DeterminationOfKnight",
                "RingOfGust",
                "BasicCarleonSword",
                "OldCross",
                "MagesNecklace",
                "HatredStone",
                "Unknown",
            ]
        )
        b = Build()
        bid = b.offer("TheRing", q)
        self.assertNotIn(
            bid["remove"], ("BasicCarleonArmor", "DimLightDarkQuartz", "DeterminationOfKnight")
        )
        self.assertEqual(bid, b.offer("TheRing", q | dict(rarity="anything", seed=42, stage=10)))
        menu = PendingSwap()
        menu.propose(
            q,
            1,
            dict(
                task="gear",
                code=98,
                object=dict(category="DroppedGear", name="DroppedGear/TheRing/Dropped", popup=True),
            ),
            b,
        )
        self.assertTrue(menu.active)
        self.assertEqual(menu.control(q | dict(blocked=True), 156, cmd)["code"], 18192)
        self.assertEqual(menu.history[0]["result"], "cancel_requested")


if __name__ == "__main__":
    unittest.main(verbosity=2)
