"""Pair a live solve with its positive control and one withheld-feedback solve.

Only the original result drives the actor. A different shadow target does
not measure the result of following that target in the game.
"""
import argparse,csv,hashlib,json,math,statistics
from collections import Counter
from pathlib import Path

def digest(f):
    with f.open('rb')as a:return hashlib.file_digest(a,'sha256').hexdigest()
def load(f):
    with f.open(encoding='utf-8-sig')as g:
        r=csv.DictReader(g,delimiter='\t')
        if not r.fieldnames or len(r.fieldnames)!=len(set(r.fieldnames)):
            raise ValueError("schema")
        for row in r:
            if None in row or None in row.values():raise ValueError("columns")
            yield row

def compare(row,c):
    if any(row[k]!=c[k] for k in ('room','from','tick','goalX','x','y'))or row['goal']!=c['to']:
        raise ValueError("misaligned context")
    if c['planStage'] not in ('1','2')or int(row['marks'])<=0:
        raise ValueError('no decision')
    if (row['to']!=c['choice'] or row['filtered']!=c['alternativeChecks']
        or row['marks']!=c['redirectedEdges']):raise ValueError("live summary")
    flag=row['to']!=row['altTo']
    if int(flag)!=int(row['firstChanged']):raise ValueError('inconsistent ablation tag')
    if flag and row['changed']!='1':raise ValueError("changed target")
    if not math.isfinite(float(row['micros']))or float(row['micros'])<0:raise ValueError("latency")
    equal=row['copyMatch']=='1'
    return dict(tick=int(c['tick']),room=int(c['room']),version=int(c['version']),
        source=int(row['from']),goal=int(row['goal']),chosen=int(row['to']),alternative=int(row['altTo']),
        changed=flag,full=row['changed']=='1',shape_matched=equal,filtered=int(row['filtered']),
        launched=c['age']=='0'and c['guided']=='1',actual=int(c['mask']),suggested=int(c['proposedMask']),
        time_us=float(row['micros']))

def study(folder,events):
    flow=folder/'steering.tsv';peer=folder/'route_pair.tsv'
    rec=json.loads(events.read_bytes())
    if rec['files']['steering.tsv']!=digest(flow):raise ValueError('trajectory')
    by={int(x['tick']):x for x in rec['contacts']}
    controls={int(x['tick']):x for x in load(flow)}
    rows=[];last=-1
    for raw in load(peer):
        t=int(raw['tick'])
        if last>=t or t not in controls:raise ValueError('missing or duplicate steering frame')
        last=t
        u=compare(raw,controls[t])
        if u['launched']:
            act=by.get(t)
            if act is None or act['target']!=u['chosen']:raise ValueError('origin')
            u['land']=act['observed'];u['end']=act['end'];u['switched']=act['switched'];u['outside']=act['other_input']
        rows.append(u)
    if set(t for t,c in controls.items() if int(c["redirectedEdges"])>0 and c["planStage"]in('1','2'))!={v['tick']for v in rows}:
        raise ValueError('incomplete pair coverage')
    ok=all(u['shape_matched'] for u in rows)
    result=dict(paired=len(rows),identical=sum(x['shape_matched'] for x in rows),
                extra_us=sum(r['time_us'] for r in rows),valid=ok,with_exposure=bool(rows))
    if ok and rows:
        result.update(first_changed=sum(x['changed']for x in rows),
            full_changed=sum(x['full']for x in rows),filtered=sum(x['filtered']>0 for x in rows),
            observed_hits=sum(x['changed'] and x.get('end')=='hit'for x in rows),
            launched_after_change=sum(x['changed']and x['launched']for x in rows))
    return dict(tag=folder.parent.name,info=result,rows=rows,source=digest(flow),paired=digest(peer),
         metadata=digest(events),code=digest(Path(__file__)),
         scope="Only the live output was executed. A duplicate-on failure invalidates all counterfactual interpretations.")

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ['folder','contacts','out']:p.add_argument(k,type=Path)
    a=p.parse_args();result=study(a.folder,a.contacts)
    with a.out.open('x',encoding='utf8')as g:json.dump(result,g,indent=1,sort_keys=True,allow_nan=False)
    print(result['tag'],result['info'])
