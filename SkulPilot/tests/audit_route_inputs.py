"""Bind a complete mode-2 replay to independent route records, without loading Unity."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import math
import struct
import subprocess

IDENTITY="tick room from goal marks filtered".split()
TARGETS="to op depth delay jump dash altTo altOp altDepth altDelay altJump altDash".split()
COORDINATES="goalX x y launch aim altLaunch altAim".split()


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def rows(text):
    r=csv.DictReader(io.StringIO(text),delimiter="\t")
    if not r.fieldnames or len(r.fieldnames)!=len(set(r.fieldnames)):
        raise ValueError("unusable header")
    for item in r:
        if None in item or None in item.values():
            raise ValueError("incorrect number of fields")
        yield item


def real(text):
    value=float(text)
    if not math.isfinite(value):
        raise ValueError("nonfinite coordinate")
    return struct.pack("<f",value)


def align(solved, pairs, states, tape):
    if not tape or len(tape)%4:
        raise ValueError("button length")
    observed={}
    last=-1
    for r in states:
        t=int(r["tick"])
        if not last<t<len(tape)//4 or int(r["mask"])!=struct.unpack_from("<I",tape,4*t)[0]:
            raise ValueError("steering order or button")
        last=t
        if r["planStage"] in ("1","2") and int(r["redirectedEdges"])>0:
            observed[t]=r
    results=[]
    for i,(c,x) in enumerate(zip(solved,pairs,strict=True)):
        t=int(c["tick"])
        if (int(c["index"])!=i or t not in observed or (i and t<=results[-1]["tick"])):
            raise ValueError("query order")
        r=observed.pop(t)
        if x["copyMatch"]!="1" or int(c["marks"])<=0:
            raise ValueError("invalid control")
        if any(int(c[k])!=int(x[k]) for k in IDENTITY+TARGETS):
            raise ValueError("captured decision")
        if any(real(c[k])!=real(x[k]) for k in COORDINATES):
            raise ValueError("captured coordinates")
        for k,m in (("room","room"),("from","from"),("version","version"),("to","choice"),("goal","to"),
                    ("filtered","alternativeChecks"),("marks","redirectedEdges")):
            if int(c[k])!=int(r[m]):
                raise ValueError("state "+k)
        if any(real(c[k])!=real(r[k])for k in ("goalX","x","y")):
            raise ValueError("position")
        different=int(c["to"])!=int(c["altTo"])
        if x["firstChanged"]!=str(int(different)) or (different and x["changed"]!="1"):
            raise ValueError("changed first choice")
        results.append(dict(tick=t,issued=int(r["mask"]),to=int(c["to"]),off=int(c["altTo"]),changed=different))
    if observed or not results:
        raise ValueError("missing decision or no exposure")
    return results


def verify(reader,folder):
    files={n:folder/n for n in ("actions.bin","route_pair.tsv","steering.tsv","solve-inputs.bin")}
    expected={k:sha(f) for k,f in files.items()}
    binary=sha(reader)
    proc=subprocess.run([str(reader.resolve(strict=True)),str(files["solve-inputs.bin"]),"2"],
        capture_output=True,timeout=90,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if proc.returncode!=0:
        raise ValueError("mode-2 reader rejected the stream or reported incomplete sampling")
    pairs=rows(files["route_pair.tsv"].read_text(encoding="utf-8-sig"))
    states=rows(files["steering.tsv"].read_text(encoding="utf-8-sig"))
    solved=rows(proc.stdout.decode("utf-8-sig"))
    result=align(solved,pairs,states,files["actions.bin"].read_bytes())
    if sha(reader)!=binary or expected!={k:sha(p)for k,p in files.items()}:
        raise ValueError("input changed during inspection")
    return dict(files=expected,reader=binary,code=sha(Path(__file__)),rows=result,
                checks=proc.stderr.decode("utf-8-sig").strip(),
                scope="Agreement between an isolated planner and corresponding trace records only. No playable state was restored.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reader",type=Path,help="locally built offline C# reader")
    p.add_argument("folder",type=Path)
    p.add_argument("destination",type=Path)
    args=p.parse_args()
    doc=verify(args.reader,args.folder)
    with args.destination.open("x",encoding="utf8") as out:
        json.dump(doc,out,sort_keys=True,indent=1,allow_nan=False)
    print("matched paired decisions",len(doc["rows"]))
