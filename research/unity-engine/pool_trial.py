"""Optional read-only runtime counters for the already verified five-phase probe."""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
from engine_run import envroot, here, must, read, save, sha, slug
from build_probe import replace, before, after
import peak_phase
from pulse_sampling import MIB, triggers

FILES = ("pool_trial.py","pulse_sampling.py","support/PulseSelection.cs.in",
         "support/PoolSample.cs.in",*peak_phase.FILES)
ENVIRONMENT = ("LAB_POOL_SAMPLE","LAB_PEAK_PHASE")
TARGETS = (*peak_phase.TARGETS,"PulseSelection.cs","PoolSample.cs")
INTEGERS = ("index","flag","collections","buffer","persistent","slice")
LONGS = ("start","before","initial_high","rss","managed","used","allocated","reserved","unused",
         "after","final_high","rss_after","end")
FIELDS = np.dtype([(name,"<i4") for name in INTEGERS]+[(name,"<i8") for name in LONGS])
SIGNATURE = b"PULSES01"


def edit(src):
    changes=peak_phase.edit(src)
    code=changes["PeakPhase.cs"].decode("utf8")
    code=replace(code,"internal static class PeakPhase {","internal static partial class PeakPhase {")
    code=after(code,"log.Write(Stopwatch.Frequency);","InitializeRuntime();")
    code=after(code,"log.Write(usage.privateBytes.ToUInt64());log.Write(usage.high.ToUInt64());",
               "RecordRuntime(tick*5+slot,usage);")
    code=before(code,"var file=log;log=null;enabled=false;","CloseRuntime(completed);")
    changes["PeakPhase.cs"]=code.encode("utf8")
    for name in TARGETS[-2:]:
        changes[name]=(here/"support"/(name+".in")).read_bytes()
    return changes


def deploy(name):
    import player_overlay
    player_overlay.deploy(name)
    dest=envroot("SKUL_EVIDENCE")/"work"/slug(name)
    module=dest/"player_overlay.py"
    must(sha(module)==sha(here/module.name),"staged adapter")
    body=before(module.read_text(encoding="utf8"),"    elif mode=='motor':",
                "    elif mode=='pool':\n        import pool_trial as impl\n")
    module.write_text(body,encoding="utf8",newline="\n")
    save(dest/"pool-source.json",dict(base=sha(here/module.name),derived=sha(module),method=sha(Path(__file__))))


def inputs(e,tag,stage,prior,write):
    sealed=read(here/"pool-source.json")
    must(sha(here/"player_overlay.py")==sealed["derived"] and sealed["method"]==sha(Path(__file__)),"seal")
    earlier=e/"核验/pulse_sampling28.json"
    src=e/"核验/phasefull27_pulses.json"
    sample=read(earlier)
    must(sample["verification"]==sha(src) and sample["program"]==sha(here/"pulse_sampling.py")
         and len(sample["rows"])==4 and all(r["selection"]["crest_included"] and
         not r["selection"]["extreme_missed"] for r in sample["rows"]),"history")
    scope=next((e/"方法").glob("237-*.md"))
    evidence=dict(scope=sha(scope),earlier=sha(earlier),prior=None)
    if stage=="calibrate" and not prior:
        return [("tree",6000,"control"),("tree",6000,"observe"),
                ("hero",12000,"observe"),("hero",12000,"control")],evidence
    must(stage=="rooms" and prior,"stage")
    p=e/"核验"/(slug(prior)+"_pool.json")
    q=read(p)
    must(q["technical"] and q["extend"] and q["stage"]=="calibrate","calibration")
    evidence["prior"]=sha(p)
    return [("castle",36000,"observe"),("mirror",36000,"observe")],evidence


def switches(s,r,e):
    if s["prior"]:
        baseline=read(e/"核验"/(slug(s["prior"])+"_pool.json"))
        must(baseline["program"]==s["program"] and baseline["code"]==s["methods"],"same program")
    must(r["variant"] in ("control","observe"),"mode")
    return dict(LAB_PEAK_PHASE="observe",LAB_POOL_SAMPLE=r["variant"])


def unpack(blob,raw,hz):
    import struct
    must(FIELDS.itemsize==128 and len(blob)>=24 and hz>0 and blob[:8]==SIGNATURE,"runtime format")
    frequency,=struct.unpack_from("<q",blob,8)
    n,points=struct.unpack_from("<ii",blob,len(blob)-8)
    must(0<n<=points==len(raw) and frequency==hz and len(blob)==n*128+24,"runtime size")
    samples=np.frombuffer(blob,dtype=FIELDS,offset=16,count=n)
    selection=triggers(raw)
    idx=np.flatnonzero(selection)
    must(len(idx)==n and np.array_equal(idx,samples["index"]) and
         np.array_equal(selection[idx],samples["flag"]),"trigger coverage")
    must(np.array_equal(raw["private"][idx],samples["before"]) and
         np.array_equal(raw["high"][idx],samples["initial_high"]),"paired operating system counters")
    must(np.all(samples["start"]>=raw["wall"][idx]) and np.all(samples["end"]>=samples["start"]),"time bracket")
    more=idx+1<len(raw)
    must(np.all(samples["end"][more]<=raw["wall"][idx[more]+1]) and
         np.all(samples["final_high"][more]<=raw["high"][idx[more]+1]),"next sample")
    must(np.all(samples["after"]>0) and np.all(samples["after"]<=samples["final_high"])
         and np.all(samples["initial_high"]<=samples["final_high"]),"peak ordering")
    must(np.all(np.diff(samples["collections"])>=0) and np.all(samples["collections"]>=0)
         and all(np.all(samples[k]>=0) for k in ("allocated","reserved","unused","managed","used","buffer","slice"))
         and all(np.all(samples[k]>0) for k in ("rss","rss_after"))
         and np.all(np.isin(samples["persistent"],(0,1))),"counters")
    return samples


def summarize(samples,raw,hz):
    high=np.diff(raw["high"],prepend=raw["high"][0])
    net=np.diff(raw["private"],prepend=raw["private"][0])
    peak=int(np.argmax(high)) if max(high)>0 else None
    by={int(z):i for i,z in enumerate(samples["index"])}
    active=all(np.all(samples[k]>0) for k in ("allocated","reserved","managed","used"))
    changing=(abs(samples["after"]-samples["before"])>MIB)|(samples["final_high"]-samples["initial_high"]>MIB)
    def observation(i):
        r=samples[i]
        return dict(**{k:int(r[k]) for k in (*INTEGERS,*LONGS)},unstable=bool(changing[i]))
    def describe(j):
        if j not in by or by[j]==0:
            return None
        i=by[j]
        now,prev=observation(i),observation(i-1)
        return dict(index=j,tick=j//5,part=peak_phase.PHASES[j%5],gain=int(high[j]),jump=int(net[j]),
                    elapsed_ms=(now["start"]-prev["start"])*1000/hz,previous=prev,now=now,
                    changes={k:now[k]-prev[k] for k in ("before","allocated","reserved","unused","managed","used","collections")},
                    follow=[observation(by[h]) for h in range(j+1,min(j+6,len(raw))) if h in by])
    extremes=[int(x)for x in np.flatnonzero(abs(net)>=32*MIB)]
    must(all(k in by for k in extremes),"extremes")
    return dict(samples=len(samples),active=bool(active),unstable=int(changing.sum()),
                read_seconds=float((samples["end"]-samples["start"]).sum()/hz),
                max_gain_index=peak,max_gain=None if peak is None else describe(peak),
                large_steps=[describe(x)for x in extremes],
                settings=[list(map(int,x)) for x in sorted(set(zip(samples["buffer"],samples["slice"],samples["persistent"])))],
                units="raw bytes, collection counts, within-stream ticks. Settings are readings, not active allocation size.")


def measure(v,folder,actor,q):
    # Both arms have the five marks. Only the second set of counters changes.
    base=peak_phase.measure(dict(v,variant="observe"),folder,actor,q)
    extra=folder/"pool-samples.bin"
    if v["variant"]=="control":
        must(not extra.exists(),"control record")
        return dict(**base,runtime=None)
    _,raw=peak_phase.parse((folder/"peak-intervals.bin").read_bytes(),len(actor[0]["tick"]),actor[1])
    rows=unpack(extra.read_bytes(),raw,actor[1])
    results=summarize(rows,raw,actor[1])
    must(results["read_seconds"]<=base["measured"]+1e-6,"nested duration")
    return dict(**base,runtime=results,source=sha(extra))


def conclude(e,q,rows):
    short=q["stage"]=="calibrate"
    must([z["arm"]for z in rows]==(["control","observe","observe","control"]if short else ["observe","observe"]),"design")
    for r in rows:
        r["data"]["external_difference"]=r["resources"]["peak_private"]-r["data"]["body"]["peak"]
    usable=all(z["data"]["runtime"]["active"]for z in rows if z["arm"]=="observe")
    ok=short and usable and all(z["measurement"]["aligned"] and z["data"]["ratio"]<.05
          and abs(z["data"]["external_difference"])<=32 for z in rows)
    return dict(extend=bool(ok),usable=usable,
                scope="Separate calls cannot establish atomicity or allocation owner. No settings changed.")


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="deploy":
        deploy(sys.argv[2])
    else:
        raise SystemExit("Use the registered staged player_overlay workflow")
