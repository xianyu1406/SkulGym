"""Use a variable interval only in the analytic movement forecast."""
import struct
from collections import Counter
from statistics import fmean
from flight_projection import geometry,encode,pack_scene,measured,score,distribution
from jump_witness import require
from character_clock import pulses

MODES=("legacy","retained","first","held","global_one","observed_clocks","actual_turns","actual_turns_clocks")
UNAVAILABLE=("observed_clocks","actual_turns","actual_turns_clocks")


def write_packet(play,dest,frames,clocks):
    names={"":0}
    for f in frames:
        if f["form"]not in names:names[f["form"]]=len(names)
    order,layout=geometry(play)
    with dest.open("xb")as out:
        out.write(struct.pack("<8sii",b"SGRATE01",len(frames),len(order)))
        pack_scene(out,order,layout)
        for i,(f,c)in enumerate(zip(frames,clocks,strict=True)):
            require(f["t"]==c["t"]==i and f["room"]==c["room"]and f["unity"]==c["unity"],"time boundary")
            out.write(encode(f,layout.get((f["room"],f["version"])),names))
            out.write(struct.pack("<iff",c["channels"],c["global_dt"],c["animation"]))


def rate(q):
    if not q["has_animation"]:return "absent"
    t=60*q["animation"]
    return "stopped" if t==0 else "slow" if t<.9 else "fast" if t>1.1 else "normal"


def verify(paths,old,stamps):
    counts=Counter()
    if old is not None:
        require(old.keys()==paths.keys(),"different input set")
    for t,row in paths.items():
        if old is not None:
            for earlier,recent in (("feedback","legacy"),("carry","retained"),("turn_carry","actual_turns")):
                require(row[recent]==old[t][earlier],"comparator did not reproduce the old run")
            counts["old"]+=1
        if not row["legacy"][0]["drop"]:
            require(row["legacy"]==row["retained"],"changed a launch without descent")
            counts["initial_non_drop"]+=1
        if abs(stamps[t]["global_dt"]*60-1.)<1.e-6:
            require(row["retained"]==row["global_one"],"global at unit time")
            counts["global_parity"]+=1
        if stamps[t]["has_animation"] and abs(stamps[t]["animation"]*60-1.)<1.e-6:
            require(row["retained"]==row["first"]==row["held"],"normal rate")
            counts["initial_parity"]+=1
        counts["all"]+=1
    return dict(counts)


def classify_trajectory(row,frames,clocks,case):
    t=row["t"];c=clocks[t];base=frames[t];count=row["observed"]or 0
    rate0=rate(c);moving=frames[t:t+count]
    usable=bool(count and row["correct_event"]and row["instant"]and row["same_body"]and row["same_scene"]and row["no_extra"])
    exact=usable and all((p["key"]&3)==(base["key"]&3)for p in moving)
    nexts=clocks[t+1:t+count+1]
    difference=sum(rate(x)!=rate0 for x in nexts)
    later_only=rate0=="normal"and difference>0
    extrap=None
    if 0<t<len(frames)-1:
        prev=frames[t-1];after=frames[t+1]
        if all(x["room"]==base["room"]and x["form"]==base["form"] and x["epoch"]==base["epoch"] for x in (prev,after)):
            extrap=((2*base["x"]-prev["x"]-after["x"])**2+(2*base["y"]-prev["y"]-after["y"])**2)**.5
    return dict(row,case=case,uniform=exact,allow_turn=usable,repeat=extrap,when=rate0,animation=c["animation"],
                 global_dt=c["global_dt"],clock_shift=difference,delayed_change=later_only,
                 uncertain=not c["has_animation"] or any(not x["has_animation"]for x in nexts))


def consolidate(items):
    out={}
    same=[r for r in items if r["uniform"]]
    turning=[r for r in items if r["allow_turn"]]
    groups=dict(all=items,uniform=same,allow_turn=turning,uniform_drop=[r for r in same if r["kind"]=="drop"],
       uniform_other=[r for r in same if r["kind"]!="drop"],
       uniform_scaled=[r for r in same if r["when"] in ("slow","fast","stopped")],
       uniform_after=[r for r in same if r["delayed_change"]],
       turn_scaled=[r for r in turning if r["when"]in ("slow","fast","stopped")],
       valid_open=[r for r in items if r["proposed"]and r["when"]in ("slow","fast","stopped")])
    for grp,events in groups.items():
        values={label:score([q["models"][label]for q in events if q["proposed"]])for label in MODES}
        out[grp]=dict(n=len(events),modes=values,launch=dict(Counter(z["when"]for z in events)),
                later_change=sum(q["delayed_change"]for q in events),
                same_map=sum(q["measurable"]for q in events),
                missing_initial=sum(not q["proposed"] for q in events),
                missing_clock=sum(q["uncertain"]for q in events),
                previous=distribution([q["repeat"]for q in events if q["repeat"]is not None and q["proposed"]]))
    return out
