"""Observe loaded AssetBundle *membership*, without loading contents or enabling a profiler."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import numpy as np
from engine_run import envroot, here, must, read, save, sha, slug
from build_probe import before, after
import peak_phase
import pool_trial

FILES = ("bundle_trial.py","pool_trial.py","support/BundleWindow.cs.in",*pool_trial.FILES)
TARGETS = (*pool_trial.TARGETS,"BundleWindow.cs")
ENVIRONMENT = (*pool_trial.ENVIRONMENT,"LAB_CONTAINER_WINDOW")
MIB=1<<20


def edit(src):
    changes=pool_trial.edit(src)
    code=changes["PoolSample.cs"].decode("utf-8")
    code=after(code,"runtime.Write(Watch.Frequency);","BeginContainers();")
    code=after(code,"            total++;","NoteContainers(index);")
    code=before(code,"BinaryWriter dest=runtime;runtime=null;","FinishContainers(selection.Next);")
    changes["PoolSample.cs"]=code.encode("utf8")
    changes["BundleWindow.cs"]=(here/"support/BundleWindow.cs.in").read_bytes()
    return changes


def deploy(name):
    import player_overlay
    player_overlay.deploy(name)
    out=envroot("SKUL_EVIDENCE")/"work"/slug(name)
    script=out/"player_overlay.py"
    must(sha(script)==sha(here/script.name),"fresh adapter")
    code=before(script.read_text("utf8"),"    elif mode=='motor':",
                "    elif mode=='containers':\n        import bundle_trial as impl\n")
    script.write_text(code,encoding="utf8",newline="\n")
    save(out/"bundle-source.json",dict(base=sha(here/script.name),derived=sha(script),method=sha(Path(__file__))))


def inputs(e,tag,stage,prior,write):
    m=read(here/"bundle-source.json")
    must(m["derived"]==sha(here/"player_overlay.py") and m["method"]==sha(Path(__file__)),"adapter")
    proof=e/"核验/allocation_stage28.json"
    earlier=e/"核验/poolpilot28_pool.json"
    game=envroot("SKUL_LAB")/"content"
    settings=game/"Skul_Data/StreamingAssets/aa/settings.json"
    files=read(e/"基准/installation.json")["files"]
    must(sha(settings)==files[settings.relative_to(game).as_posix()]["sha"] and
         read(settings)["m_ProfileEvents"] is False,"existing profiler settings")
    must(read(earlier)["extend"] and read(earlier)["technical"] and
         read(proof)["code"]==sha(here/"allocation_stage.py"),"known experiment")
    meta=dict(earlier=sha(earlier),previous=sha(proof),settings=sha(settings),scope=sha(next((e/"方法").glob("244-*.md"))))
    if stage=="calibrate" and prior is None:
        return [("tree",6000,"control"),("tree",6000,"observe"),
                ("hero",12000,"observe"),("hero",12000,"control")],meta
    must(stage=="rooms" and prior,"phase")
    file=e/"核验"/(slug(prior)+"_containers.json")
    reference=read(file)
    must(reference["extend"] and reference["technical"] and reference["stage"]=="calibrate","calibration evidence")
    meta["calibration"]=sha(file)
    return [("castle",36000,"observe"),("mirror",36000,"observe")],meta


def switches(s,r,e):
    if s["prior"]:
        ref=read(e/"核验"/(slug(s["prior"])+"_containers.json"))
        must(ref["program"]==s["program"]and ref["code"]==s["methods"],"same program")
    must(r["variant"]in ("control","observe"),"arms")
    return dict(LAB_POOL_SAMPLE="observe",LAB_PEAK_PHASE="observe",
                LAB_CONTAINER_WINDOW="observe" if r["variant"]=="observe" else "none")


def read_samples(blob,hz,markers,observations):
    must(len(blob)>=24 and blob[:8]==b"SGLOAD01" and struct.unpack_from("<q",blob,8)[0]==hz,"format")
    n,points=struct.unpack_from("<ii",blob,len(blob)-8)
    must(0<n==len(observations) and points==len(markers),"measurement coverage")
    offset=16
    rows=[]
    end_earlier=0
    for r in observations:
        must(offset+28<=len(blob)-8,"truncated header")
        index,fault,begin,k=struct.unpack_from("<iiqi",blob,offset)
        offset+=20
        must(index==int(r["index"]) and 0<=fault<=8 and 0<=k<=4096 and (not fault or not k),"index")
        must(offset+k*4+8<=len(blob)-8,"truncated members")
        identities=struct.unpack_from("<"+"i"*k,blob,offset)
        offset+=4*k
        end,=struct.unpack_from("<q",blob,offset)
        offset+=8
        must(list(identities)==sorted(set(identities)) and 0 not in identities,"unique ids")
        must(end>=begin>=int(r["end"])>=end_earlier and (index+1==points or end<=int(markers[index+1]["wall"])),"interval")
        end_earlier=end
        rows.append((index,fault,begin,end,identities))
    must(offset==len(blob)-8,"tail")
    return rows


def membership(series,raw,hz,actor):
    seen={};previous=None;changes=[];failures=[];lengths=[];cost=0
    for index,code,opening,end,ids in series:
        cost+=end-opening
        if code:
            failures.append((index,code))
            previous=None
            continue
        lengths.append(len(ids))
        members=set(ids)
        if previous is not None and previous!=members:
            changes.append(dict(mark=index,tick=index//5,added=len(members-previous),removed=len(previous-members),count=len(members)))
        previous=members;seen[index]=len(ids)
    usable=not failures and bool(lengths) and min(lengths)>0
    threshold=np.flatnonzero(np.abs(np.diff(raw["private"].astype("<i8")))>=32*MIB)+1
    change=[z["mark"]for z in changes]
    def locate(j):
        cliff=int(raw["private"][j])-int(raw["private"][j-1])
        end=min(j+5,len(raw)-1)
        window=list(range(j,end+1))
        t=j//5
        missing=actor["map"][t]==0
        return dict(mark=j,tick=t,stage=peak_phase.PHASES[j%5],change=cliff,room=int(actor["room"][t]),
                    missing=bool(missing),fixed=int(actor["fixedAfter"][t]-actor["fixed"][t]),
                    same=(j in change) if usable else None,
                    adjacent=any(i in change for i in window) if usable and all(i in seen for i in window) else None,
                    nearby=[x for x in changes if abs(x["tick"]-t)<=120] if usable else None)
    return dict(observed=len(series),valid=len(lengths),usable=usable,faults=failures[:6],
                minimum=min(lengths,default=None),maximum=max(lengths,default=None),transitions=changes,
                spent=cost/hz,extreme=[locate(int(k))for k in threshold],
                scope="Container IDs are local to this process only. Missing coverage is not a negative event.")


def measure(v,folder,actor,q):
    base=pool_trial.measure(dict(v,variant="observe"),folder,actor,q)
    ext=folder/"bundle-window.bin"
    if v["variant"]=="control":
        must(not ext.exists(),"reference")
        return dict(**base,bundles=None)
    _,raw=peak_phase.parse((folder/"peak-intervals.bin").read_bytes(),len(actor[0]["tick"]),actor[1])
    pulse=pool_trial.unpack((folder/"pool-samples.bin").read_bytes(),raw,actor[1])
    data=read_samples(ext.read_bytes(),actor[1],raw,pulse)
    details=membership(data,raw,actor[1],actor[0])
    must(details["spent"]+base["runtime"]["read_seconds"]<=base["measured"]+1.e-6,"nested cost")
    return dict(**base,bundles=details,container_source=sha(ext))


def conclude(e,q,rows):
    short=q["stage"]=="calibrate"
    must([z["arm"]for z in rows]==(["control","observe","observe","control"]if short else ["observe","observe"]),"design")
    for r in rows:
        r["data"]["external_difference"]=r["resources"]["peak_private"]-r["data"]["body"]["peak"]
    seen=all(z["data"]["bundles"]["usable"] for z in rows if z["arm"]=="observe")
    ok=short and seen and all(z["measurement"]["aligned"] and z["data"]["ratio"]<.05
          and abs(z["data"]["external_difference"])<=32 for z in rows)
    return dict(extend=bool(ok),usable=bool(seen),
                scope="Identity only. No engine optimization, asset mutation or profiler setting change.")


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="deploy":
        deploy(sys.argv[2])
    else:
        raise SystemExit("Use the registered staged player_overlay workflow")
