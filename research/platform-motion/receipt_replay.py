"""Build the time-ordered input interface and verify first eligible opportunities independently."""
from collections import Counter
from pathlib import Path
import struct

from air_handover import read_table
from jump_witness import flag, rise, require, LAUNCH, link_event
from post_input import stage_inputs

STRUCT = struct.Struct("<17i")
KINDS = ("none", "applied", "discontinuous", "readback", "left_origin", "missing_owner",
         "new_plan", "action", "expired", "offer", "end")
STEPS = 24


def packet(path):
    frames = stage_inputs(path)
    steer = {int(x["tick"]):x for x in read_table(path / "steering.tsv")}
    solves = {int(x["tick"]) for x in read_table(path / "lift-bids.tsv")}
    return frames,steer,solves


def known(r):
    return (flag(r,"seen") and flag(r,"valid") and not flag(r,"transformed") and
            r["body_live"] and not r["locked"] and r["sampled"] == 262143)


def at_edge(s):
    return bool(s and int(s["requested"]) and int(s["guided"]) and
                min(int(s[x]) for x in ("age","to","source","target")) >= 0 and s["source"] != s["target"])


def ready(f, op):
    return (not flag(f,"block") and not flag(f,"bound") and not f["guard"] and f["active"] > 0 and
            (op != 2 or bool(f["deck"] & 1)))


def owner(f):
    return f["actor"] if f["fight"] else 0


def serial(f):
    return sum(f[k] for k in LAUNCH)


def emit_row(f, s, code, planning):
    def get(name):
        return int(s[name]) if s else -1
    if s:
        require(get("tick") == f["t"] and get("room") == f["room"] and get("version") == f["version"] and
                get("mask") == f["key"] and get("held") == f["held"], "movement row")
    op = get("movement")
    received = bool(get("proposedMask") == f["key"] and not (f["key"] & ~27))
    fields = (known(f), flag(f,"ground"), get("requested")==1, get("guided")==1, planning, ready(f,op),
              not f["key"] & ~11, rise(f), not f["held"] & 16, received)
    bits = sum(int(v) << i for i,v in enumerate(fields))
    return STRUCT.pack(f["t"], f["room"], f["version"], f["player"], code, f["epoch"], f["floor"],
                       get("to"), get("source"), get("target"), op, owner(f), serial(f), f["held"],
                       f["key"], get("age"), bits)


def write(path, frames, steer, solves):
    names = {}
    # An ID is assigned on first sight and has no effect besides equality.
    rows = bytearray()
    for i,r in enumerate(frames):
        require(i == r["t"], "clock")
        rows.extend(emit_row(r,steer.get(i),names.setdefault(r["form"],len(names)),i in solves))
    with path.open("xb") as f:
        f.write(struct.pack("<8sii",b"SGOFFER1",len(frames),len(names)))
        f.write(rows)


def begins(r, rec):
    # Use the underlying request conditions directly, not the input packet bits.
    return bool(at_edge(rec) and known(r) and flag(r,"ground") and r["floor"] == int(rec["source"])
                and int(rec["age"]) == 0 and rise(r) and not r["key"] & ~27 and r["key"] == int(rec["proposedMask"]))


def review(frames, steer, solves, t):
    a, start = frames[t],steer[t]
    require(begins(a,start), "start without a committed movement")
    for j in range(t+1, min(len(frames),t+STEPS+2)):
        b = frames[j]
        r = steer.get(j)
        if (not known(b) or any(b[k] != a[k] for k in ("room","version","player","form","epoch"))
                or serial(b)<serial(a)):
            return j,"discontinuous"
        if b["held"] != frames[j-1]["key"]:
            return j,"readback"
        if serial(b) != serial(a):
            return j,"applied"
        if not flag(b,"ground") or b["floor"] != a["floor"]:
            return j,"left_origin"
        if j > t+STEPS:
            return j,"expired"
        if b["key"] & ~11:
            return j,"action"
        if not at_edge(r):
            return j,"missing_owner"
        if (j in solves or any(start[k] != r[k] for k in ("to","source","target","movement")) or
                int(r["age"]) != j-t or (owner(a) and owner(b) and owner(a) != owner(b))):
            return j,"new_plan"
        if not b["held"] & 16 and ready(b,int(start["movement"])):
            return j,"offer"
    return len(frames),"end"


def score(frames, steer, t, j, status):
    a, s = frames[t], steer[t]
    event, lag, _ = link_event(frames,t)
    case = dict(t=t, closed=j, state=status, delay=j-t, intended=int(s["movement"]),
                source=int(s["source"]), target=int(s["target"]), goal=int(s["to"]),
                room=a["room"], version=a["version"], form=a["form"], actor=owner(a),
                key=a["key"], restricted=flag(a,"block"), initial=a["stage"], event=event, event_lag=lag)
    if status != "offer":
        return case
    b = frames[j]
    require(serial(b)==serial(a) and not b["key"] & ~11 and at_edge(steer[j]), "colliding proposal")
    early = []
    next_press = action = arrived = stop = None
    for i in range(j+1,min(len(frames),t+121)):
        r = frames[i]
        if not known(r) or r["held"] != frames[i-1]["key"] or any(r[x]!=a[x] for x in ("player","room","version","form","epoch")):
            stop=i-j
            break
        if action is None and serial(r)!=serial(a):
            action=i-j
            if next_press is None:
                early.append(i-j)
        if next_press is None and rise(r):
            next_press=i-j
        if arrived is None and flag(r,"ground") and r["floor"] == case["target"]:
            arrived=i-j
    case.update(now=b["key"], shift=b["x"]-a["x"], before=b["held"], first_motion=action,
                next_press=next_press, arrival=arrived, cut=stop, possible_late=early)
    return case


def verify(path, data):
    frames,steer,solves = data
    expected = [t for t,r in enumerate(frames) if begins(r,steer.get(t))]
    content = path.read_bytes()
    require(content[:8]==b"SGOFFER2" and len(content)==8+12*(1+len(expected)), "issue count")
    records = []
    for i,t in enumerate(expected):
        start, finish, status = struct.unpack_from("<3i",content,8+12*i)
        require(start==t and 1<=status<len(KINDS), "launch order")
        j, kind = review(frames,steer,solves,t)
        require(j==finish and kind==KINDS[status], "decision mismatch")
        records.append(score(frames,steer,t,j,kind))
    counts=Counter(r["state"] for r in records)
    require(struct.unpack_from("<3i",content,len(content)-12)==(-1,len(records),counts["offer"]), "response closure")
    return dict(n=len(frames), records=records, totals=dict(counts))
