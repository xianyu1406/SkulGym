"""Pre-register whole-family tests. No trial score is consulted when assigning seeds."""

from cohort55 import *


def sets(challenger):
    d = read(CFG / "cohorts.json")
    old = [[448377, "16(Clone)"], [336722, "17(Clone)"], [471710, "25(Clone)"]]
    arms = ["near", "budget", challenger]
    reg = design(old + d["known"], arms)
    reg += design(old, ["neural_hold", "no_hold"])
    single = design(d["single"], arms)
    # Chain assignment is independent of outcomes and includes failure of room one.
    chain = design(d["chain"], ["near"], 2)
    for items, seed in zip((reg, single, chain), (55101, 55102, 55103)):
        random.Random(seed).shuffle(items)
    return dict(K=reg, S=single, T=chain)


def protocol(challenger):
    return dict(
        version="5.5",
        arms=["near", "budget", challenger],
        control="Shared frozen V5 network, causal defence, navigation, reward and door arbitration. near uses live closest. Primary comparison differs in selection only.",
        task="Natural first available control. No prefix. Wave Empty and zero readback, enabled reward or live gate. Gate must show popup, the command must be received, new room index and usable map, 10 consecutive ready frames and observed directional response in new room. Every assignment retained.",
        split="K original 16/17 regression and 25 development plus two disjoint seeds per type, no_hold and neural_hold ablation only on original seeds. S four excluded families, five survey seeds each. T ten new starts from first room. Enter T only after S finishes. If S has any family below 3/5 for near, T is exploratory.",
        reward="Separate open, drop observed, interaction, confirmed inventory delta and retention. Positive gold delta required for coin reward. Optional healing separate. Unknown and unclaimed kept.",
        budget="3800 ticks per room; pending gate transition may finish after the decision deadline. 460 transition limit, 200 response limit. Failure on death, stuck, terminal, timeout, technical. No retake or initial rejection replacement.",
        criteria="Rank by single-room confirmed exits over all assignments, then confirmed rewards, survival, no stalled segment of 480 frames, total loss, exit HP, and time. No screening by grades. HP objectives 70,85 at 100 initial HP; report actual exit mean and survival-weighted exit HP, plus all-terminal HP.",
        decisions="No room, seed, path label or hidden time inputs. Environment stream includes live sensor fields. No manual changes between rooms. Transition resources checked for HP/Gear/Gold/CD.",
    )


def seal(challenger):
    plans = sets(challenger)
    notes = protocol(challenger)
    write(CFG / "exam.json", notes)
    for name, plan in plans.items():
        freeze(
            name,
            plan,
            notes | dict(panel=name),
            [*assets(), CFG / "exam.json", *(OUT / q / "session.json" for q in SURVEYS)],
        )
