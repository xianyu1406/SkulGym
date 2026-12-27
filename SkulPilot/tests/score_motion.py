"""Score one-step motion predictions made before each next real observation."""
from __future__ import annotations
import argparse, collections, hashlib, json, math, pathlib, subprocess, time
from pathlib import Path

def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def score(exe, folder):
    path=folder/"steering.tsv"
    data=subprocess.run([str(exe),str(path)],capture_output=True,check=True,text=True,encoding="utf8")
    lines=data.stdout.splitlines()
    assert lines[0].startswith("checks\t") and lines[1].startswith("observed\t")
    checks=int(lines[0].split("\t")[1])
    count,miss,uncertain=map(int,lines[1].split("\t")[1:])
    totals=collections.defaultdict(lambda:[0]*5)
    forms=collections.defaultdict(dict)
    for line in lines[2:]:
        kind,form,n,*values=line.split("\t")
        nums=[int(n),*map(float,values)]
        assert len(nums)==5 and nums[0]>0 and all(math.isfinite(x) and x>=0 for x in nums)
        assert kind not in forms[form]
        forms[form][kind]=nums
        totals[kind]=[x+y for x,y in zip(totals[kind],nums)]
    if totals:
        for key in ("carry","lateral","local_speed"):
            assert totals[key][:2]==totals["response"][:2]
    return dict(inputs={p.name:sha(p)for p in [path,folder/"actions.bin"]},checks=checks,
                rows=count,readback_errors=miss,sample_coverage_unknown=uncertain,by_form=forms,totals=totals)

def summarize(runs):
    sums=collections.defaultdict(lambda:[0]*5)
    for r in runs:
        for kind,row in r["totals"].items():
            sums[kind]=[x+y for x,y in zip(sums[kind],row)]
    return {k:dict(n=n,prior_mae=a/n,mae=b/n,prior_rmse=math.sqrt(c/n),rmse=math.sqrt(d/n),
                   relative_mae=(b/a-1 if a else None)) for k,(n,a,b,c,d) in sums.items()}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("exe",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("folders",type=Path,nargs="+")
    args=p.parse_args()
    if args.output.exists():p.error("use a fresh file")
    results={};start=time.perf_counter()
    for folder in args.folders:
        tag=folder.parent.name+"/"+folder.name
        if tag in results:raise ValueError("duplicate")
        results[tag]=score(args.exe.resolve(),folder)
    summary=summarize(results.values())
    body=dict(schema=1,units="game position per control",scope="matching sequential commands only",
              driver=sha(__file__),replay=sha(args.exe),runs=results,summary=summary,
              wall_seconds=time.perf_counter()-start)
    with args.output.open("x",encoding="utf8")as f:json.dump(body,f,allow_nan=False,indent=1,sort_keys=True)
    for k,v in sorted(summary.items()):
        print(k,v["n"],*(round(v[x],6)for x in ("prior_mae","mae","prior_rmse","rmse")))

if __name__=="__main__":
    main()
