"""Exploratory time-to-divergence analysis, conditional on identical delivered commands."""
from time_review import *
from itertools import combinations
from collections import defaultdict

def first(a,b):
    n=min(a.num,b.num)
    def early(k):
        x=a(k)[:n];y=b(k)[:n]
        i=np.flatnonzero(x!=y)
        return int(i[0])if len(i)else None
    q=paired(a,b)
    must(q['commands']['mask']['changed']==0 and not q['commands']['held']['changed'],'script')
    groups={k:d['first'] for k,d in q['groups'].items()}
    hits={k:early(k)for k in ('proposed','enemy','objects','bullets','risk9','cooldown')}
    hits.update({k:(None if (w:=early(k))is None else w+1)for k in ('hp','damage','taken','vx','px','gold','kills')})
    t=min([v for v in groups.values()if v is not None]or[n+1])
    causes=sorted(k for k,v in groups.items()if v==t)
    return dict(common=n,matched=t>n,earliest=causes,first_observation=None if t>n else t,
                start={**groups,**hits},all_rng_equal_before_motion=groups['random']is None or
                (groups['position']is not None and groups['random']>=groups['position']))
def report(name,tag):
    root=envroot('SKUL_EVIDENCE')
    p=root/'核验'/slug(name);out=root/'核验'/slug(tag);out.mkdir()
    rows=read(p/'paired.json')
    items=[];launch=[]
    for k,v in enumerate(rows['paired']):
        h=name+'_'+str(k+1).zfill(2)
        traces={key:Trace(root/'实验'/(h+key)/'slot01')for key in ('a1','a2','b1','b2')}
        for role,t in traces.items():
            lag=np.diff(t('stamp'))/t.frequency
            launch.append(dict(case=k+1,role=role,start_unity=int(t('unity')[0]),fixed_delta=discontinuities(t),frames=t.num,
                    warm_hz=1/float(np.mean(lag[:min(len(lag),120)])),unscaled=float(t('unscaled').sum()),
                    in_game=float(t('delta').sum()),nominal=t.num/60))
        for u,w in combinations(traces,2):
            m=first(traces[u],traces[w])
            items.append(dict(case=k+1,left=u,right=w,kind=u[0]+w[0],**m))
    summary0={}
    for key in ('aa','bb','ab'):
        group=[v for v in items if v['kind']==key]
        summary0[key]=dict(n=len(group),earliest=Counter('+'.join(a['earliest'])or'censored'for a in group),
          starts={k:dict(n=len(q),median=float(statistics.median(q))if q else None)for k in group[0]['start']for q in [[r['start'][k]for r in group if r['start'][k]is not None]]},
          before_damage=sum(1 for v in group if v['start']['random']is not None and (v['start']['damage']is None or v['start']['random']<v['start']['damage'])))
        print(key,len(group),summary0[key]['earliest'],{k:v['median']for k,v in summary0[key]['starts'].items()if k in ('random','damage','position','physics','proposed')})
    save(out/'starts.json',dict(events=items,launches=launch,summary=summary0,source=sha(p/'paired.json'),code=sha(Path(__file__))))
if __name__=='__main__':report(sys.argv[1],sys.argv[2])
