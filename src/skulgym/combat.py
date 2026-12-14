"""Public V3 input, event and masked policy adapters. No simulator internals needed."""

import torch

from . import layout as L

GROUPS = (0, 1, 2, 4, 8, 16, *(n for n in range(32) if n.bit_count() > 1))
EVENTS = (
    "start",
    "cast",
    "targets",
    "fire",
    "hurt",
    "evaded",
    "critical",
    "buffered",
    "end",
    "attempt",
)
MOVES = ("idle", "AttackA", "AttackB", "JumpAttack", "SkullThrowing", "Rebone", "Jump", "Dash")
FEATURES = (
    "x",
    "y",
    "vx",
    "vy",
    "facing",
    "ground",
    "hp",
    "throw_cd",
    "recall_cd",
    "throw_ready",
    "recall_ready",
    "head_dx",
    "head_dy",
    "target_dx",
    "target_dy",
    "second_dx",
    "second_dy",
    "bolt_dx",
    "bolt_dy",
    "bolt_vx",
)


def encode(direction=0, *, jump=False, dash=False, attack=False, throw=False, recall=False):
    if direction not in (-1, 0, 1):
        raise ValueError("direction must be -1, 0 or 1")
    bits = sum(int(active) << j for j, active in enumerate((jump, dash, attack, throw, recall)))
    return 3 * GROUPS.index(bits) + (1 if direction < 0 else 2 if direction else 0)


def hold(action):
    if not 0 <= action < 96:
        return 0
    return 0 if GROUPS[action // 3] & 2 else action % 3


def policy(env, window):
    """Sample once after each step. All distances are relative game units.
    The raw tensor returned by step() remains available for debugging.
    """
    if not env.config.combat:
        raise ValueError("requires combat configuration")
    shared, valid = window.read()
    s = env.state
    c = env.config
    active = s[:, L.HEAD] > 0
    t1 = (s[:, L.BHP] > 0) & (c.combat > 1)
    t2 = (s[:, L.HP2] > 0) & (c.targets == 2)
    bolt = s[:, L.ARROW_T] > 0
    ok = torch.ones_like(active)
    values = torch.stack(
        [
            s[:, L.HP] / c.player_hp,
            s[:, L.SCD] / c.skill_cd,
            s[:, L.CD2] / c.recall_cd,
            env._flags[:, 12].float(),
            env._flags[:, 15].float(),
            (s[:, L.HEAD_X] - s[:, L.X]) * 0.001,
            (s[:, L.HEAD_Y] - s[:, L.Y]) * 0.001,
            (s[:, L.BX] - s[:, L.X]) * 0.001,
            (s[:, L.BY] - s[:, L.Y]) * 0.001,
            (s[:, L.X2] - s[:, L.X]) * 0.001,
            (s[:, L.Y2] - s[:, L.Y]) * 0.001,
            (s[:, L.ARROW_X] - s[:, L.X]) * 0.001,
            (s[:, L.ARROW_Y] - s[:, L.Y]) * 0.001,
            s[:, L.ARROW_D] * float(c.bolt_speed * c.hz / 1000),
        ],
        1,
    )
    good = torch.stack([ok, ok, ok, ok, ok, active, active, t1, t1, t2, t2, bolt, bolt, bolt], 1)
    return torch.cat((shared, torch.where(good, values, 0.0)), 1), torch.cat((valid, good), 1)
