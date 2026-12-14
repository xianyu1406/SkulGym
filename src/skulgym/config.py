"""The arena's calibration surface. Distances are milliunits, times are ticks."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Rules:
    hz: int = 60
    repeat: int = 4
    horizon: int = 3600
    width: int = 18000
    height: int = 9500
    ledge1_left: int = 2500
    ledge1_right: int = 6700
    ledge1_y: int = 2200
    ledge2_left: int = 10900
    ledge2_right: int = 15200
    ledge2_y: int = 2800
    spawn_x: int = 4200
    boss_spawn_x: int = 13700
    spawn_jitter: int = 1100
    player_half: int = 350
    player_h: int = 1200
    player_hp: int = 100
    speed: int = 125
    accel: int = 22
    drag: int = 26
    gravity: int = 14
    jump: int = 276
    air_jump: int = 245
    fall_limit: int = 380
    dash_speed: int = 390
    dash_ticks: int = 9
    dash_safe: int = 7
    dash_cd: int = 32
    hurt_safe: int = 24
    atk_wind: int = 5
    atk_live: int = 4
    atk_end: int = 8
    atk_reach: int = 1650
    atk_h: int = 1450
    atk_dmg: int = 12
    skill_wind: int = 9
    skill_live: int = 6
    skill_end: int = 12
    skill_reach: int = 3900
    skill_h: int = 2450
    skill_dmg: int = 35
    skill_cd: int = 120
    boss_half: int = 710
    boss_h: int = 2050
    boss_hp: int = 360
    boss_speed: int = 48
    stand_off: int = 1280
    chase_ticks: int = 39
    chase_jitter: int = 26
    recover_ticks: int = 20
    swipe_wind: int = 20
    swipe_live: int = 6
    swipe_reach: int = 2680
    swipe_h: int = 1650
    swipe_dmg: int = 15
    pillar_wind: int = 33
    pillar_live: int = 10
    pillar_half: int = 1550
    pillar_h: int = 5600
    pillar_dmg: int = 19
    volley_wind: int = 24
    volley_live: int = 1
    shot_count: int = 5
    shot_speed: int = 155
    shot_spread: int = 32
    shot_vy: int = -14
    shot_y: int = 1050
    shot_half: int = 155
    shot_ttl: int = 115
    shot_dmg: int = 10
    # Fixed-point rewards per HP, per illegal decision and at terminal (1/1000).
    reward_deal: int = 4
    cost_hit: int = 10
    cost_illegal: int = 1
    bonus_win: int = 1000
    cost_lose: int = 1000
    # Opt-in locomotion laboratory. Public state is still in milliunits.
    flat: int = 0
    motion_v2: int = 0
    speed_sub: int = 0
    jump_sub: int = 0
    air_jump_sub: int = 0
    gravity_sub: int = 0
    dash_window: int = 0
    # V3: 0 legacy, 1 isolated, 2 geometry targets, 3 Ent, 4 archer.
    combat: int = 0
    targets: int = 1
    target2_x: int = 15400
    a_ticks: int = 36
    a_cast: int = 12
    a_back: int = 736
    a_down: int = 208
    a_up: int = 1557
    a_front: int = 1217
    a_damage: int = 6
    b_ticks: int = 30
    b_cast: int = 6
    b_back: int = 596
    b_down: int = 322
    b_up: int = 1485
    b_front: int = 1205
    b_damage: int = 8
    air_ticks: int = 24
    air_cast: int = 5
    air_back: int = 500
    air_down: int = 363
    air_up: int = 1362
    air_front: int = 1260
    air_damage: int = 7
    throw_ticks: int = 21
    fire_at: int = 3
    recall_ticks: int = 33
    recall_cd: int = 180
    head_y0: int = 740
    head_flight: int = 49
    head_damage: int = 20
    head_radius: int = 100
    chain_a: int = 24
    chain_b: int = 18
    b_buffer: int = 14
    buffer_ticks: int = 16
    jump_cancel: int = 1
    dash_cancel: int = 1
    skill_cancel: int = 1
    attack_cancel: int = 1
    throw_cancel: int = 1
    crit_permille: int = 0
    enemy_wind: int = 45
    enemy_period: int = 107
    enemy_range: int = 2200
    enemy_reach: int = 1120
    enemy_back: int = 320
    enemy_height: int = 1600
    stagger: int = 0
    protection: int = 0
    bolt_speed: int = 110
    bolt_y: int = 600
    bolt_radius: int = 100
    bolt_damage: int = 5
    patrol_edge: int = 12100
    patrol_wait: int = 32
    archer_alert: int = 10040
    archer_range: int = 7220
    release_offset: int = 1050
    ent_delay: int = 32
    ent_reach: int = 1520
    dash_curve: tuple[int, ...] = ()

    def vector(self):
        scalars = asdict(self)
        curve = list(scalars.pop("dash_curve"))
        return [*scalars.values(), *curve, *([0] * (32 - len(curve)))]

    def __post_init__(self):
        if self.combat and (not self.motion_v2 or self.flat):
            raise ValueError("V3 needs motion_v2 with flat=0")
        if self.combat and self.targets > 1 and self.target2_x >= self.width:
            raise ValueError("second target outside arena")
        if not isinstance(self.dash_curve, (list, tuple)):
            raise ValueError("dash_curve must be a sequence")
        object.__setattr__(self, "dash_curve", tuple(self.dash_curve))
        if len(self.dash_curve) > 32 or any(
            type(v) is not int or not 0 <= v <= 5000000 for v in self.dash_curve
        ):
            raise ValueError("invalid dash samples")
        if self.motion_v2 and len(self.dash_curve) != self.dash_ticks:
            raise ValueError("one dash_curve value per tick required")
        zeros = {
            "spawn_jitter",
            "chase_jitter",
            "boss_speed",
            "stand_off",
            "dash_safe",
            "hurt_safe",
            "atk_wind",
            "atk_end",
            "skill_wind",
            "skill_end",
            "shot_spread",
            "reward_deal",
            "cost_hit",
            "cost_illegal",
            "bonus_win",
            "cost_lose",
            "ledge1_left",
            "ledge2_left",
            "ledge1_y",
            "ledge2_y",
            "shot_count",
            "dash_cd",
            "skill_cd",
            "drag",
        }
        for name, value in asdict(self).items():
            if name == "dash_curve":
                continue
            low = -2000 if name == "shot_vy" else int(name not in zeros)
            high = 10000000 if name == "horizon" else 30000
            if name in {"flat", "motion_v2"}:
                low, high = 0, 1
            if name.endswith("_sub"):
                low, high = -500, 500
            if name == "dash_window":
                low, high = 0, 32
            if name == "combat":
                low, high = 0, 4
            if name == "targets":
                low, high = 1, 2
            if name in ("stagger", "protection"):
                low = 0
            if name == "crit_permille":
                low, high = 0, 1000
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{name} must be an integer in [{low}, {high}]")
        if self.repeat > 64 or self.shot_count > 8 or self.dash_safe > self.dash_ticks:
            raise ValueError("repeat <= 64, shot_count <= 8, dash_safe <= dash_ticks")
        if self.player_h >= self.height or self.boss_h > self.height or self.shot_y > self.height:
            raise ValueError("invalid vertical geometry")
        for x, half in [(self.spawn_x, self.player_half), (self.boss_spawn_x, self.boss_half)]:
            margin = half + self.spawn_jitter
            if not margin <= x <= self.width - margin:
                raise ValueError("spawn with jitter must fit in the arena")
        for left, right, top in self.ledges:
            if not 0 <= left < right <= self.width or top > self.height - self.player_h:
                raise ValueError("invalid platform")
        if self.shot_half > 2000 or self.player_half > 5000 or self.player_h > 8000:
            raise ValueError("collision geometry exceeds integer budget")
        if (
            max(
                self.speed,
                self.jump,
                self.air_jump,
                self.fall_limit,
                self.dash_speed,
                self.shot_speed,
                abs(self.shot_vy) + 7 * self.shot_spread,
            )
            > 5000
        ):
            raise ValueError("velocity exceeds the fixed-point collision budget")
        if max(self.reward_deal, self.cost_hit) > 10000:
            raise ValueError("reward overflow")

    @property
    def ledges(self):
        return (
            (self.ledge1_left, self.ledge1_right, self.ledge1_y),
            (self.ledge2_left, self.ledge2_right, self.ledge2_y),
        )

    @classmethod
    def load(cls, path: str | Path):
        return cls(**json.loads(Path(path).read_text(encoding="utf-8-sig")))
