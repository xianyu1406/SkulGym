"""Preserve all guidance invocations and a separate count of delivered control positions.

Same-tick repetitions are verifiable if the independent navigator recorded
the calls and every field of the proposals is identical. A changed proposal
has no unique attribution to a single earlier guide and is rejected.
"""
from collections import Counter
from itertools import groupby
import struct

from observation_packets import (digest,read_table,FILES,need,damage_rows,contact_checks,ground_rows,
                                 verify_visits,verify_follow)


def repeated(commands, states, tape, dispatch):
    periods=[]
    positions=[]
    call_totals=Counter()
    prior=-1
    for t, cluster in groupby(commands, key=lambda c:int(c["tick"])):
        group=list(cluster)
        need(prior < t < len(tape) and t in states and t in dispatch, "guidance order")
        prior=t
        if len(group)>1:
            d=dispatch[t]
            need(len(group)==int(d["navCount"]) and int(d["issued"])==tape[t],"unbound calls")
            need(all(row==group[0] for row in group),"conflicting same-tick instructions")
            need(int(d["nav"])==int(group[0]["after"]),"navigation return")
            periods.append(dict(t=t,count=len(group),room=int(group[0]["room"]),
                                source=int(group[0]["source"]),target=int(group[0]["target"]),
                                op=int(group[0]["op"]),mask=int(group[0]["after"]),final=tape[t]))
        # Check eligibility and direction for each original call, not a sample.
        for r in group:
            call_totals.update(verify_follow([r],states,tape))
        positions.append(group[0])
    results=verify_follow(positions,states,tape)
    need(call_totals["n"]==len(commands) and results.get("n",0)==len(positions),"units")
    return results,dict(count=len(commands),calls=dict(call_totals),repeats=periods,
                         extra=len(commands)-len(positions),decisions=len(positions))


def observe(play):
    tape = [x for x, in struct.iter_unpack("<I", (play / "actions.bin").read_bytes())]
    cases = list(read_table(play / "solve-visits.tsv"))
    commands = list(read_table(play / "guide-commands.tsv"))
    phases = {int(x["tick"]) for group in (cases, commands) for x in group}
    states = {}
    for s in read_table(play / "steering.tsv"):
        t = int(s["tick"])
        need(0 <= t < len(tape) and tape[t] == int(s["mask"]), "control identity")
        if t in phases:
            need(t not in states, "duplicate observation")
            states[t] = s
    packets, meta = damage_rows(play / "damage-packets.bin")
    need(not meta["omitted"], "unresolved contact limit")
    credit = contact_checks(packets, list(read_table(play / "impacts.tsv")),
                            list(read_table(play / "hurt-receipts.tsv")), len(tape))
    complete, counts = ground_rows(play / "all-ground.bin")
    subset, sub = ground_rows(play / "solve-inputs.bin")
    need(counts["hz"] == sub["hz"] == meta["hz"] and sub["omitted"] == 0, "matched clock")
    costs = verify_visits(cases, counts["attempted"], list(read_table(play / "lift-bids.tsv")), complete,
                          subset, list(read_table(play / "route_pair.tsv")), states, counts["hz"])
    dispatch = {}
    for index,row in enumerate(read_table(play/"key-stages.tsv")):
        t = int(row["tick"])
        need(index==t and t < len(tape) and int(row["issued"])==tape[t],"submitted commands")
        if t in phases:
            dispatch[t]=row
    guided,multiple = repeated(commands, states, tape, dispatch)
    return dict(controls=len(tape), contacts=dict(meta, **credit), requests=dict(counts, **costs), legacy=sub,
                guidance=guided, multiple=multiple, files={p: digest(play / p) for p in (*FILES,"key-stages.tsv")})
