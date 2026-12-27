"""Flag real closed support sequences during a continuous goal, independent of local success."""
from pathlib import Path
import argparse,csv,hashlib,json,math,statistics

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def read(p):return json.loads(p.read_bytes())

def examine(run,events):
    path=run/'steering.tsv'
    if events["files"]["steering.tsv"]!=sha(path):raise ValueError("stale trajectory")
    with path.open(encoding="utf8") as f:
        by={int(x['tick']):x for x in csv.DictReader(f,delimiter="\t")}
    legs=[];episodes=[];current=None
    for a in events['contacts']:
        st=a["tick"];ed=st+a["age"];q=by[st]
        if a["end"] not in ("hit","intermediate","returned") or a["other_input"]:
            current=None;continue
        def agreed(start,end,ref):
            for t in range(start,end):
                x=by.get(t)
                if not x or x['requested']!='1' or x['inputLock']!='0' or x['sampled']!='262143':return False
                if any(x[k]!=ref[k]for k in ['room','version','head','to']):return False
                if (abs(float(x['goalX'])-float(ref['goalX']))>.35 or abs(float(x['goalY'])-float(ref['goalY']))>.35):return False
                if int(x["mask"])&~(1|2|8|16|32):return False
            return True
        if not agreed(st,ed,q) or int(q["from"])<0 or int(q["from"])!=a["source"]:
            current=None;continue
        if (current is None or current["legs"][-1][3]!=a['source'] or
            not agreed(current["legs"][-1][1],ed,by[current["start"]])):
            current=dict(start=st,room=a['room'],layout=a['layout'],form=a['form'],
                target=[float(q["goalX"]),float(q["goalY"])],legs=[])
            episodes.append(current)
        # Use observed contact, not the nominal destination.
        leg=[st,ed,a['source'],a['observed'],a['target']]
        current["legs"].append(leg)
        legs.append(leg)
    revisits=0;short=0;pairs=0;closed=[];occupied=set()
    for a in episodes:
        seen={a["legs"][0][2]:0}
        pending=[]
        for j,(start,end,src,actual,goal) in enumerate(a["legs"]):
            pairs+=int(j>0)
            if actual in seen:
                at=seen[actual]
                size=j-at+1
                first=a["legs"][at][0]
                if size>=2:
                    revisits+=1;short+=int(size==2)
                    lo,hi=by[first],by[end]
                    delta=math.hypot(float(hi['x'])-float(lo['x']),float(hi['y'])-float(lo['y']))
                    pending.append(dict(first=first,end=end,legs=size,net=delta,
                        hp_change=float(hi['shownHp'])-float(lo['shownHp']),
                        damage=float(hi['damageTaken'])-float(lo['damageTaken']),
                        kills=int(hi['kills'])-int(lo['kills'])))
                    occupied.update(range(first,end))
            seen[actual]=j+1
        if pending:closed.append(dict(**a,closed=pending))
    # Returning to a different end of a long platform can be useful.
    # Require repeated closure, small displacement, and zero kills for
    # the more specific oscillation indicator. Do not silently remove exceptions.
    repeats=[];window=set()
    for a in closed:
        small=[x for x in a["closed"] if x["net"]<=1.25 and x["kills"]==0]
        if len(small)>=2:
            repeats.append([a["start"],len(small),a["room"],a["target"]])
            for z in small:window.update(range(z['first'],z['end']))
    return dict(tag=events['tag'],source=sha(path),legs=len(legs),episodes=len(episodes),adjacent=pairs,
         revisits=revisits,reversals=short,covered_controls=len(occupied),repeated=repeats,
         repeated_controls=len(window),cases=closed)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path);p.add_argument("contacts",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    report=examine(a.run,read(a.contacts))
    with a.output.open('x',encoding="utf8")as f:json.dump(report,f,indent=1,allow_nan=False,sort_keys=True)
    print({k:v for k,v in report.items() if k not in ("source","cases")})
