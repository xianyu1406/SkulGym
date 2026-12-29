"""Check release-time geometry, control wrappers and one-time ground offers.

Only prior frames enter the online motor estimate. A static reconstruction
does not recover dynamic costs. An original solve-bound copy is reported
separately when its complete initial state was actually stored.
"""
from collections import defaultdict
from pathlib import Path
import struct

from air_handover import number, read_table, digest
from flight_projection import geometry, encode, pack_scene, consume, motor_check, compare_geometry, FIELDS
from joint_binary import MOTOR
from jump_witness import require
from movement_stages import records
from observation_packets import ground_rows

LINE = struct.Struct("<3i4f")
QUERY = struct.Struct("<12i3f")
MOVE = struct.Struct("<7i2f")
PLAN = struct.Struct("<4B7i3f")
PLAN_KEYS = "valid complete boundary exhausted kind mask target op depth duration work departure aim land".split()
TRAVEL_KEYS = "mask leave step support roof wall risk x y".split()


def make_packet(play, path, entries):
    order, terrain = geometry(play)
    frames = records(play)
    names = {"":0}
    graph = defaultdict(list)
    for row in read_table(play / "graph.tsv"):
        if row["kind"] == "move":
            k = int(row["room"]), int(row["version"])
            require(k in terrain and terrain[k]["t"] == int(row["tick"]), "unbound graph")
            graph[k].append((int(row["id"]),int(row["target"]),int(row["flags"]),
                             *(number(row,h) for h in ("left","right","seconds","penalty"))))
    focus = {r["closed"] for r in entries}
    steer = {int(x["tick"]):x for x in read_table(play / "steering.tsv") if int(x["tick"]) in focus}
    bound = play / "all-ground.bin"
    if not bound.exists():
        bound = play / "solve-inputs.bin"
    checkpoints,budget = ground_rows(bound)
    prepared = []
    for r in entries:
        i, t = r["t"], r["closed"]
        m = steer[t]
        k = r["room"],r["version"]
        require(r["state"] == "offer" and (int(m["room"]),int(m["version"])) == k and int(m["age"]) == t-i,
                "released request")
        source, dest, goal, op = (int(m[x]) for x in ("source","target","to","movement"))
        require((source,dest,goal,op) == (r["source"],r["target"],r["goal"],r["intended"]), "same plan")
        require(sum(a[:3] == (source,dest,op) for a in graph[k]) == 1, "missing unique edge")
        values = [i,t,source,dest,goal,op,t-i,*(int(m[x]) for x in ("left","right","delay","second","boost")),
                  *(number(m,u) for u in ("launch","land","goalX"))]
        prepared.append(dict(request=values, contact=any(q["tick"]==i for q in checkpoints),
                             before=r["before"], current=r["now"], ceiling=int(m["ceiling"]),
                             active=bool(int(m["guided"])), previous=r["key"], known_map=terrain[k]["t"]))
    if not path.exists():
        with path.open("xb") as f:
            f.write(struct.pack("<8sii",b"SGREL001",len(frames),len(order)))
            pack_scene(f,order,terrain)
            for i,r in enumerate(frames):
                require(i == r["t"], "clock")
                names.setdefault(r["form"],len(names))
                f.write(encode(r,terrain.get((r["room"],r["version"])),names))
            for key in order:
                f.write(struct.pack("<i",len(graph[key])))
                for line in graph[key]:
                    f.write(LINE.pack(*line))
            packet=bound.read_bytes()
            f.write(struct.pack("<i",len(packet)))
            f.write(packet)
            f.write(struct.pack("<i",len(entries)))
            for r in prepared:
                f.write(QUERY.pack(*r["request"]))
    return dict(bound=digest(bound), coverage=budget, controls=len(frames), epochs=len(order),
                entries=prepared, sample=digest(path), geometry=compare_geometry(play))


def travel(f):
    v = dict(zip(TRAVEL_KEYS,consume(f,MOVE),strict=True))
    require((v["step"] == -1 and v["support"] == -1 or
             0 < v["leave"] <= v["step"] <= 120 and v["support"] >= 0) and
            0 <= v["mask"] <= 59 and 0 <= min(v["roof"],v["wall"],v["risk"]) and
            max(v["roof"],v["wall"],v["risk"]) <= 120, "movement result")
    return v


def proposal(f):
    r = dict(zip(PLAN_KEYS,consume(f,PLAN),strict=True))
    require(all(r[k] in (0,1) for k in PLAN_KEYS[:4]) and 0 <= r["work"] <= 18000, "simulation budget")
    if r["valid"]:
        require(r["target"] >= 0 and r["depth"]>0 and r["kind"] in (1,2,3), "proposed movement")
        r["travel"] = travel(f)
        if r["kind"] == 2:
            require(r["mask"] == r["travel"]["mask"], "first command")
    else:
        require(r["kind"] == 0 and r["mask"] == -1 and r["target"] == -1, "absent alternative")
    return r


def lawful(case, plan):
    _,_,src,dst,_,op = case["request"][:6]
    if not plan or not plan["valid"] or plan["kind"] != 2:
        return False
    step = plan["travel"]
    return bool(plan["complete"] and plan["target"] == dst and plan["op"] == op and
                step["support"] == dst and not (step["roof"] or step["wall"] or step["risk"]) and
                not case["ceiling"] and not case["request"][7] and not case["request"][8] and
                not case["before"] & 16 and plan["mask"] & 24 == (24 if op == 2 else 16) and
                not plan["mask"] & 32 and case["current"] & ~11 == 0 and src != dst)


def evaluate(play, forecast, submission):
    controls=submission["controls"]
    estimates={}
    findings=[]
    with forecast.open("rb") as f:
        require(f.read(8)==b"SGREL002" and consume(f,"<i")== (controls,), "observations")
        for i in range(controls):
            estimates[i] = dict(zip(FIELDS,consume(f,MOTOR),strict=True))
        n,verified = consume(f,"<ii")
        require(n==len(submission["entries"]) and verified==submission["coverage"]["written"], "solution count")
        for case in submission["entries"]:
            tick, current, src, dst, goal, op = consume(f,"<6i")
            require(case["request"][:6] == [tick,current,src,dst,goal,op], "matching case")
            keep, restart = travel(f),travel(f)
            static=proposal(f)
            used, = consume(f,"<B")
            require(used in (0,1) and used == case["contact"], "original graph scope")
            copy=proposal(f) if used else None
            valid_static=lawful(case,static)
            valid_copy=lawful(case,copy) if used else None
            findings.append(dict(tick=tick,when=current,src=src,dst=dst,goal=goal,op=op,
                                 old_key=case["current"],persist=keep,restart=restart,static=static,actual_copy=copy,
                                 aligned=keep["mask"]==case["current"],resend_support=restart["support"]==dst,
                                 opportunity=valid_static,checkpoint=valid_copy,velocity=estimates[current]))
        require(consume(f,"<2i")==(-1,n) and not f.read(1), "incomplete replay")
    check=motor_check(play,estimates)
    require(not check["different"], "calibration drift")
    return dict(cases=findings, verification=check, original_count=verified)
