"""Frozen-model challenge. Translate the player away during windup, then dash back.
Separate from the blind set. No entity writes or injected hits.
"""

from design import save

rows = []
for retreat in (18, 23):
    for age in range(10, 19):
        seq = [2] * 51 + [0] * 9 + [1] * retreat + [2]
        at = 105 - age
        assert len(seq) < at
        keys = seq + [0] * (at - 1 - len(seq)) + [6] + [0] * 45
        rows.append(
            dict(
                name=f"close{retreat}_{age}",
                keys=keys,
                scene="combat",
                seed=13791,
                split="challenge",
                group="melee_age",
                attempt_age=age,
            )
        )
for key in (3, 6):
    for age in (12, 13, 14, 15):
        seq = [2] * 51 + [0] * 10 + [1] * 22 + [2]
        at = 105 - age
        keys = seq + [0] * (at - 1 - len(seq)) + [6] + [0] * 6 + [key] + [0] * 39
        rows.append(
            dict(
                name=f"cancel{key}_{age}",
                keys=keys,
                scene="combat",
                seed=13791,
                split="challenge",
                group="dash_break",
                attempt_age=age,
            )
        )
save("challenge", rows)
