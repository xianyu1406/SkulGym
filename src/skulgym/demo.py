"""Lightweight scripted sparring for debugging. No learning or rendering."""

import torch

from . import layout as L


def spar(env):
    s = env.state
    c = env.config
    if c.flat:
        # Repeat a short two-sided drill within the width of the calibration arena.
        phase = s[:, L.T] % 256
        local = phase % 128
        d = torch.where(phase < 128, 2, 1)
        a = torch.where(local < 80, d, 0)
        a = torch.where((local == 12) | (local == 28), d + 3, a)
        return torch.where(local == 40, d + 6, a).long()
    dx = s[:, L.BX] - s[:, L.X]
    direction = torch.where(dx >= 0, 2, 1)
    close = dx.abs() <= c.atk_reach + c.boss_half
    in_range = dx.abs() <= c.skill_reach + c.boss_half
    action = torch.where(close, 9 + direction, direction)
    action = torch.where(in_range & (s[:, L.SCD] == 0), 12 + direction, action)
    danger = (s[:, L.PHASE] == 1) & (s[:, L.TIMER] <= 3) & (s[:, L.PATTERN] != 1)
    approaching = ((s[:, L.SHOTS :: L.STRIDE] - s[:, L.X, None]).abs() < 1050) & (
        s[:, L.SHOTS + 4 :: L.STRIDE] > 0
    )
    danger = danger | approaching.any(1)
    action = torch.where(danger & (s[:, L.DCD] == 0), 6 + direction, action)
    return torch.where((s[:, L.MOVE] + s[:, L.DASH]) > 0, 0, action).long()
