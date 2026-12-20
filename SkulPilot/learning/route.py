"""Estimate whole-run returns for observed mirror openers.

A seed contributes at most one vote per loadout. Later versions get more weight
because older logs contain fixed navigation defects. The result ranks starting
plans, including subsequent changes to the team. It is not a causal comparison.
"""
from pathlib import Path
import argparse,json,re,collections,math,statistics
def read(p):return json.loads(p.read_bytes())
def observations(root,cut,only=None):
    rows=[]
    for loc in root.iterdir():
        key=loc.name
        if only is not None and key not in only:continue
        if not re.fullmatch('d[0-9]+',key) or int(key[1:])>cut or not (loc/'audit.json').is_file():continue
        r=read(loc/'result.json');q=r['request']
        if q['difficulty']!=10 or q['chapter']!=0 or q['start']!=0 or r['practice'] or r['kind']!='dev' or not r.get('audited'):continue
        if r['status'] not in ('death','victory','stalled','limit'):continue
        v=read(loc/'audit.json')
        if not v['valid']:continue
        first=next((s for s in map(json.loads,(loc/'progress.jsonl').read_bytes().splitlines())
              if s['chapter']=='HardmodeChapter1' and s['skull']),None)
        if not first or not first.get('nextSkull'):continue
        team='|'.join(sorted(re.sub('_[234]$','',t).lower() for t in (first['skull'],first['nextSkull'])))
        progress=max(v['chapters'] or [1])-1
        reached=(progress==4 and r['last']['map']=='0(Clone)' and r['last']['stage']==1)
        clear=int(v['cleared'] and v.get('mirror_credit',False))
        value=1.0 if clear else .10*progress+.08*int(reached)
        rows.append(dict(run=key,seed=q['seed'],policy=r['policy'],team=team,trace=r['trace'],outcome=r['status'],
                         chapter=progress+1,clear=clear,utility=round(value,5),started=r['started']))
    return sorted(rows,key=lambda x:x['started'])
def compute(rows):
    bags=collections.defaultdict(list)
    for i,r in enumerate(rows):
        weight=2**(-(len(rows)-1-i)/26)
        bags[(r['team'],r['seed'])].append((weight,r['utility']))
    groups=collections.defaultdict(list)
    for (team,seed),z in bags.items():
        mean=sum(w*y for w,y in z)/sum(w for w,y in z)
        groups[team].append((max(w for w,y in z),mean))
    all_votes=sum(groups.values(),[])
    prior=sum(w*y for w,y in all_votes)/max(.01,sum(w for w,y in all_votes))
    result={}
    for k,x in groups.items():
        mass=sum(w for w,y in x)
        score=(sum(w*y for w,y in x)+3*prior)/(mass+3)
        result[k]=dict(average=round(sum(w*y for w,y in x)/mass,5),shrunk=round(score,5),
             n=len(x),weight=round(mass,5),adjustment=round(max(-18,min(18,72*(score-prior)*min(1,len(x)/3))),4))
    return prior,result
def main():
    p=argparse.ArgumentParser()
    p.add_argument('data',type=Path);p.add_argument('out',type=Path);p.add_argument('--cut',type=int,required=True)
    p.add_argument('--snapshot',type=Path,help='Recompute just the sessions in a previous route_fit.json')
    args=p.parse_args()
    only={f['run'] for f in read(args.snapshot)['rows']} if args.snapshot else None
    rows=observations(args.data,args.cut,only)
    if only is not None and len(rows)!=len(only):raise ValueError('incomplete snapshot')
    prior,q=compute(rows)
    track=[]
    for i,row in enumerate(rows):
        before=[r for r in rows[:i] if r['seed']!=row['seed']]
        if len(before)<5:continue
        base,fit=compute(before)
        m=fit.get(row['team'],{}).get('shrunk',base)
        track.append((row['run'],(row['utility']-base)**2,(row['utility']-m)**2))
    base=statistics.mean(x[1] for x in track);model=statistics.mean(x[2] for x in track)
    print('observations',len(rows),'seeds',len({r['seed'] for r in rows}),'prior',prior,'sequential errors',base,model)
    for k,v in q.items():print(k,v)
    model_file=dict(teams=list(q),adjust=[v['adjustment'] for v in q.values()],support=[v['weight'] for v in q.values()])
    meta=dict(cut=args.cut,rows=rows,seeds=sorted({r['seed'] for r in rows}),default=prior,observations=q,chronological_with_other_seeds=dict(base=base,model=model,rows=track))
    args.out.mkdir(exist_ok=True,parents=True)
    for k,d in [('route',model_file),('route_fit',meta)]:
        (args.out/(k+'.json')).write_text(json.dumps(d,ensure_ascii=False,indent=1,allow_nan=False),encoding='utf8')
if __name__=='__main__':main()

