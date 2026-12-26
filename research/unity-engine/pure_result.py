"""De-identified frame throughput, same input coverage, no policy. Standard library."""
from pathlib import Path
import sys,json,statistics,math,hashlib
from collections import defaultdict
from itertools import combinations

def require(ok,why):
    if not ok:raise ValueError(why)
def summary(rows):
    n=len(rows)
    require(n>0,'no trial')
    require(all(0<r['wall']<=r['cold_s'] and r['n']==r['callbacks']and r['steps']>=0 and not any(r['decision'])for r in rows),'real ticks')
    count=sum(r['n']for r in rows);dt=sum(r['wall']for r in rows)
    return dict(count=count,wall=dt,hz=count/dt,physics=sum(q['steps']for q in rows)/dt,
        cold=count/sum(r['cold_s']for r in rows),cpu_per10k=10000*sum(r['cpu']for r in rows)/count,
        peak=max(r['private']for r in rows),p99=statistics.median(r['p99']for r in rows))
def pair(g):
    runs=g['runs'];assignments=[r['group']for r in runs]
    require(assignments in ([0,1,1,0],[1,0,0,1]),'crossover order')
    require(len({r['evidence']for r in runs})==4,'duplicate run')
    first=summary([r for r in runs if r['group']==0]);second=summary([r for r in runs if r['group']==1])
    expected=list(combinations(range(4),2))
    require([tuple(x[:2])for x in g['pairs']]==expected,'comparisons')
    ok=all(p[2]is True and not any(p[3:])for p in g['pairs'])
    ok=ok and all(r['n']==g['n']and r['safe']and r['role']=='engine'and r['no_proposal']for r in runs)
    ok=ok and len({r['input']for r in runs})==1 and len({r['steps']for r in runs})==1
    return dict(base=first,variant=second,
       comparable=ok,gain=second['hz']/first['hz']-1 if ok else None,
       wall_reduction=1-second['wall']/first['wall']if ok else None)
def export(names,path):
    from engine_run import envroot,read,sha,save
    e=envroot('SKUL_EVIDENCE');data=[]
    for name in names:
        path0=e/'核验'/(name+'_closed.json');v=read(path0)
        file=e/'work'/(name+'.json');protocol=read(file)
        require(v['study']==sha(file),'study')
        for i,c in enumerate(v['contrasts']):
            runs=[]
            for r in v['measured'][i*4:i*4+4]:
                b=r['lanes'][0];meta=read(e/'实验'/r['label']/'manifest.json')['options']
                require(r['case']==c['case']and r['slots']==1 and r['arm']==meta['threads'],'run')
                runs.append(dict(group=protocol['workers'].index(r['arm']),actual=b['workers'],n=r['inputs'],steps=r['steps'],
                    callbacks=r['callbacks'],wall=r['active'],cold_s=r['inclusive'],cpu=b['cpu'],private=r['peak'],p99=r['p99'],
                    decision=[b['detail_us'][j]for j in ('observe','decide','record')],no_proposal=b['zero_ai'],role=meta['mode'],
                    input=b['masks'],evidence=r['receipt'],safe=not r['alarms']and not r['page_growth']))
            pairs=[[p['left'],p['right'],p['equivalent'],p['command_changes'],p['projected_changes'],len(p['end'])]for p in c['pairs']]
            item=dict(case=c['case'],n=protocol['blocks'][i]['frames'],source=sha(path0),runs=runs,pairs=pairs)
            item['observed']=pair(item)
            require(item['observed']['comparable']==c['qualified'],'qualification')
            data.append(item)
    save(path,dict(schema='original-engine-loop/1',panels=data))
def audit(path):
    d=json.loads(path.read_bytes());require(d['schema']=='original-engine-loop/1','protocol')
    identities=set();n=0
    for g in d['panels']:
        actual=pair(g);require(actual==g['observed'],'accounting')
        roles=[]
        for i in (0,1):
            levels={r['actual']for r in g['runs']if r['group']==i}
            require(len(levels)==1,'unknown effective setting');roles.append(levels.pop())
        for r in g['runs']:
            require(r['evidence']not in identities,'reused trial')
            identities.add(r['evidence']);n+=r['n']
        print(g['case'],roles,actual['comparable'],actual['gain'],actual['wall_reduction'])
    print('ACCOUNTED',len(identities),n)
    return n
if __name__=='__main__':audit(Path(sys.argv[1]))
