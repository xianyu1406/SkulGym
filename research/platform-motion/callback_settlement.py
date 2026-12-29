"""Compare active health at the hit receiver to its two adjacent observation times.

Upper limits recorded during settlement are explanations, not features known
before the player acts. No callback amount is used to fit the current prediction.
"""
import math

from air_handover import read_table
from observation_packets import damage_rows, need
from target_health import agrees, check
from contact_terms import values
from threat_stream import stream
from live_release import available_health


def settle(record, packets, receipts):
    need(len(packets)==len(receipts)==record["n"]>0, "complete contact set")
    before = record["first"]
    following = record["following"] if record["status"] == "paired" else None
    health = before["hp"] if before else None
    maximum = before["maximum"] if before else None
    predicted = {k:health for k in ("fixed_limit","shifted","maximum_only")}
    # Each simulated remaining balance is decremented by its own prediction.
    # A future observed callback never replaces the simulated value.
    scheduled = {k:0. for k in predicted}
    events=[]
    for p,r in zip(packets,receipts,strict=True):
        now = float(r["current"])
        total = float(r["maximum"])
        cap = total - maximum if maximum is not None else None
        estimate = None
        if record["ordinary"] and before:
            proposal=math.ceil(values(p)["product"])
            balances = dict(fixed_limit=predicted["fixed_limit"],
                            shifted=min(total,predicted["shifted"]+cap),
                            maximum_only=total)
            estimate={}
            for k,b in balances.items():
                z=min(proposal,max(b,0))
                estimate[k]=z
                scheduled[k]+=z
                predicted[k]=b-z
        gap = p["raw"]+now-health if health is not None else None
        events.append(dict(index=p["index"],callback=p["raw"],measure=now,maximum=total,
                           delta=cap,shift=cap is not None and not agrees(total,maximum),
                           known=health is not None,old_gap=gap,
                           matched=bool(health is not None and agrees(p["raw"]+now,health)),
                           shifted=bool(health is not None and agrees(p["raw"]+now,health+cap)),
                           above=bool(health is not None and p["raw"]>health and not agrees(p["raw"],health)),
                           exceeds_max=p["raw"]>total and not agrees(p["raw"],total),
                           zero=agrees(now,0),one=agrees(now,1),prediction=estimate))
        health,maximum=now,total
    applied=record["ordinary"] and before is not None
    if applied:
        need(agrees(scheduled["fixed_limit"],record["capped"]), "fixed limit score changed")
    return dict(t=record["t"],victim=record["victim"],count=len(events),initial=before,after=following,
                status=record["status"],ordinary=record["ordinary"],last=record["last"],frames=events,
                callback=record["callback"],signed=scheduled if applied else None,
                unchanged=all(not v["shift"] for v in events) and before is not None,
                same_after=bool(following and agrees(maximum,following["maximum"])),
                same_current=bool(following and agrees(health,following["hp"])),
                response=health,maximum=maximum)


def summary(collection):
    hits = [x for v in collection for x in v["frames"]]
    known = [v for v in hits if v["known"]]
    both = [v for v in collection if v["initial"] and v["after"]]
    examples = [r for r in collection if r["signed"] is not None]
    changes = [v for v in known if v["shift"]]
    # Do not condition the comparison on later visibility of the target.
    comparisons={}
    for k in ("fixed_limit","shifted","maximum_only"):
        compared = [(q["signed"][k],q["callback"]) for q in examples]
        comparisons[k] = dict(n=len(examples),matched=sum(agrees(a,b) for a,b in compared),
                             error=math.fsum(abs(a-b) for a,b in compared),
                             high=sum(a>b and not agrees(a,b) for a,b in compared),
                             low=sum(a<b and not agrees(a,b) for a,b in compared))
    return dict(groups=len(collection),ordinary=sum(v["ordinary"] for v in collection), eligible=len(examples),
        multiple=sum(v["count"]>1 for v in collection),
        with_prior=sum(v["initial"] is not None for v in collection), both=len(both), contacts=len(hits),
        after_visible=sum(v["after"] is not None for v in collection),
        same_after=sum(v["same_after"] for v in collection),same_current=sum(v["same_current"] for v in collection),
        known=len(known),shifts=len(changes), shifted_contact_match=sum(v["shifted"] for v in changes),
        old_contact_match=sum(v["matched"] for v in changes),same_sum=sum(v["matched"] for v in known),
        with_shift_sum=sum(v["shifted"] for v in known),above=sum(v["above"] for v in known),
        higher_than_new=sum(v["exceeds_max"] for v in hits),
        above_during_shift=sum(v["above"] for v in changes), marked_zero=sum(v["zero"] for v in hits),
        marked_one=sum(v["one"] for v in hits), prior_unchanged_zero=sum(v["zero"] and not v["shift"] for v in known),
        prior_unchanged_one=sum(v["one"] and not v["shift"] for v in known),
        returns_at_zero=sum(agrees(v["response"],0) and not v["last"] for v in collection),
        later_increase=sum(v["after"]["hp"]>v["response"] and not v["same_current"] for v in both),
        scores=comparisons)


def audit(play):
    packets,metadata=damage_rows(play/"damage-packets.bin")
    need(metadata["omitted"]==0, "trace coverage")
    rows=list(read_table(play/"contact-health.tsv"))
    n=available_health(packets,rows)
    active=iter(rows)
    refs={q["index"]:next(active) for q in packets if not q["incoming"]}
    observations=list(stream(play/"threat-inputs.bin",{}))
    parts=check(observations,packets)
    details=[settle(q,[packets[i] for i in q["seq"]],[refs[i] for i in q["seq"]]) for q in parts]
    report=summary(details)
    need(report["contacts"]==n, "accounts")
    return dict(records=details,metrics=report,inputs=len(observations))
