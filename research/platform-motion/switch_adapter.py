"""Project measured contact traces into an identity-only switch record."""
import csv,hashlib,json,argparse,math
from dataclasses import asdict
from pathlib import Path
from support_transfers import derive,sha
from handoff_metrics import Switch,report

def token(k):
    return str(k) if k>=0 else None

def collect(folder,proof):
    saved=json.loads(proof.read_bytes())
    if saved["tag"]!=folder.parent.name:raise ValueError("mismatched episode")
    data=derive(folder,saved)
    with (folder/"steering.tsv").open(encoding="utf-8-sig")as f:rows={int(q['tick']):q for q in csv.DictReader(f,delimiter="\t")}
    flight_ids=set(data["impulses"]);entry=[]
    for e in data["measured"]:
        t=e["tick"];end=t+e["age"]
        if t not in flight_ids:continue
        old=rows[t];new=rows.get(t+1)
        observed=(new and new['room']==old['room']and new['version']==old['version']and
                  new['requested']=='1'and new['ground']=='0'and new['head']==old['head']and
                  new['held']==old['mask']and new['sampled']=='262143')
        intention=token(int(old['target']))
        revised=token(int(new['target'])) if observed else None
        result=token(e['observed'])
        ctx="same_point"
        if not result or int(old["to"])<0:ctx="incomplete"
        else:
            for j in range(t+1,end):
                cur=rows.get(j)
                if not cur or cur['requested']!='1'or int(cur["to"])<0:
                    ctx="unresolved";break
                if cur['to']!=old['to']:ctx="other_support";break
                if (abs(float(old["goalX"])-float(cur["goalX"]))>.35 or
                    abs(float(old["goalY"])-float(cur["goalY"]))>.35):ctx="moving_on_support"
        entry.append(Switch(saved["tag"],t,intention,revised,result,ctx,e["other_input"]))
    report(entry)
    return entry

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path);p.add_argument('proofs',type=Path);p.add_argument('out',type=Path)
    p.add_argument('ids',nargs='+');a=p.parse_args()
    events=[];files={}
    for name in a.ids:
        if not name.replace('_','').isalnum()or not name.isascii():raise ValueError('name')
        summary=a.proofs/(name+'.contacts.json')
        rows=collect(a.root/name/'play-0001',summary)
        events.extend(rows);files[name]=sha(summary)
    report(events)
    data=dict(schema="motion-goal-observation/1",sources=files,extractor=sha(Path(__file__)),events=list(map(asdict,events)))
    with a.out.open("x",encoding="utf8")as f:json.dump(data,f,ensure_ascii=False,indent=1,sort_keys=True)
    print(len(events))
if __name__=="__main__":main()
