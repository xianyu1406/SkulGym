"""Legal, open-loop experiments. Never change player, enemy or scene variables."""

from common41 import CFG, write


def plan(held):
    cases = []

    def put(name, keys):
        cases.append(
            dict(
                name=name,
                keys=keys,
                rep=1,
                split="independent" if held else "development",
                seed=312 if held else 45,
                scene="combat",
            )
        )

    for n in (22, 35, 47) if held else (20, 32, 44):
        for h in (1, 2):
            for delay, cancel in (
                [(0, 0), (1, 0), (3, 0), (0, 5)] if held else [(0, 0), (1, 0), (0, 6)]
            ):
                pre = [2] * n + [0] * (5 if held else 4) + [9] + [0] * 19 + [h] * 4
                b = [9 + h if delay == 0 else 9] + [0] * max(0, delay - 1) + [h] * 5 + [0] * 100
                if cancel:
                    b[cancel - 1] = 6
                put(f"stride{n}_{h}_{delay}_{cancel}", pre + b)
    for gap in (0, 9, 20, 24, 25, 42) if held else (0, 8, 16, 23, 26, 40):
        pre = [2] * (6 if held else 4) + [6] + [0] * 98
        if gap:
            pre[(6 if held else 4) + gap] = 7
        put(f"cd{gap}", pre)
    for n in (48, 53, 57) if held else (47, 51, 56):
        for d in (-2, 0, 2):
            put(f"both{n}_{d}", [2] * n + [0] * (91 + d - n - 1) + [9] + [0] * 60)
    return cases


if __name__ == "__main__":
    for label, b in (("fit", False), ("check", True)):
        write(CFG / (label + ".json"), plan(b))
