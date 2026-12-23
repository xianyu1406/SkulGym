"""Reopen cold captures and their prospectively ordered matched replays.
Report unsuccessful launch, playback disagreement and resource rows elsewhere as well.
"""
from engine_run import *
from cadence_panel import options,N
from service_review import service
from key_review import compare,ALL
from transition_review import intervals
from delivery_audit import account
from time_review import Trace,table,paired,tapetest
from block_review import interval,seed_bootstrap
from itertools import combinations
from collections import defaultdict,Counter
import statistics,numpy as np,csv

def first(mask):
    k=np.flatnonzero(mask)
    return int(k[0])if len(k)else None
def physical(t):
    f=t('fixedNext')-t('fixed')
    return f

def inspect(e,d,arm,source,case):
    h=d/'slot01';s,records=service(d);t=Trace(h)
    must(s['callback_count']==t.num and s['slots']==s['episodes']==1 and t.spec['case']==case,'cohort')
    must(t.spec['options']['extra']==options(arm),'settings')
    must(s['sentinels']['query_faults']==0 and not s['resources']['pressure'],'resource or query failure')
    limit=t.spec['options']['frames']
    must(t.num<=limit<=N and (t.num==limit or t.end['terminal']!='budget'),'extent')
    mask=tapetest(t,source)
    h0=read(t.folder/'entry.json')
    x=lambda k:t(k).astype('i4')
    check=compare(x('held'),x('pressed'),x('released'),int(h0['held']),x('inputClear'),x('inputBefore'),x('inputLast'))
    count={k:int(np.count_nonzero(b))for k,b in check.items()}
    count['binding_extra']=int(np.count_nonzero((x('inputTime')!=x('unity'))|(x('inputSeen')!=ALL)|(x('inputEnabled')!=ALL)|(x('inputDuplicate')!=0)))
    original=account(h/'meter-000.f64')
    must(original['n']==t.num and not (set(original['errors'])-{'pressed','released'}),'delivery')
    for edge in ('pressed','released'):must(original['errors'].get(edge,0)==count['raw_'+edge],'edge count')
    domain=table(h/'domain-000.tsv')
    must(domain['managed']==(0 if arm=='pace'else 83),'clock inventory')
    observer=table(h/'time-000.tsv')
    must(str(observer['paced']).lower()==str(arm=='pace').lower(),'time mode')
    marker=h/'transitions-000.tsv'
    stats=intervals(marker,t);exposure=defaultdict(list)
    with marker.open(encoding='utf-8-sig')as f:
        for r in csv.DictReader(f,delimiter='\t'):
            key=r['flags'];exposure[key].append([int(r['until'])-int(r['from']),int(r['wait'])/int(r['frequency'])])
    timing={k:dict(n=len(v),frames=sum(r[0]for r in v),lengths=[r[0]for r in v],wait=sum(r[1]for r in v))for k,v in exposure.items()}
    def milestone(where):
        i=first(where)
        if i is None:return None
        return dict(index=i,wall=float((t('endstamp')[i]-t('stamp')[0])/t.frequency),scaled=float(t('delta')[:i+1].sum()),
            physics=int(physical(t)[:i+1].sum()),paused=int(np.count_nonzero(t('speed')[:i+1]==0)))
    rows=dict(case=s['case'],arm=arm,tag=d.name,n=t.num,mode=t.end['mode'],terminal=t.end['terminal'],
        first_room2=milestone(t('roomNext')>=2),first_room3=milestone(t('roomNext')>=3),enemy=milestone(t('enemy')>0),
        progression=int(t.latest['room']),last_chapter=t.latest['chapter'],events=timing,delay=stats['delay_s'],clock=observer,
        flags=stats['phase_ticks'],used=t.num,keys=count,independent_check=original['complete'],
        speed=s['effective_active_hz'],inclusive=s['inclusive_hz'],game_speed=s['logic_speed'],reset=s['reset_s']['mean'],
        active_cpu=s['active_cpu_10k'],private=s['resources']['peak_private']['1'],observed=s['resources']['minimum'],
        p99=s['pacing_us']['p99'],elapsed=t.end['wall'],input_hash=sha(source),suggestions_changed=mask['proposed_diff'],
        exposure=int(np.count_nonzero(t('enemy')>0)),before=hashlib.sha256(struct.pack('<4i',*[int(t('random'+q)[0])for q in 'ABCD'])).hexdigest(),
        projection={k:t.latest[k]for k in ['room','hp','gold','damage','taken','kills','chapter','skull']})
    return rows,t

def compare_pair(a,b):
    x=paired(a,b);n=x['common'];missing=max(x['frames'])-n
    must(not x['commands']['mask']['changed']and not x['commands']['held']['changed'],'paired masks')
    fields='roomNext px py vx vy hp hpmax damage taken kills bosses gold bone'.split()
    core=np.logical_or.reduce([a(k)[:n]!=b(k)[:n]for k in fields])
    changes=dict(state=core,physics=physical(a)[:n]!=physical(b)[:n],
       timing=a('delta')[:n]!=b('delta')[:n],inputs=(a('pressed')[:n]!=b('pressed')[:n])|(a('released')[:n]!=b('released')[:n]),
       random=np.logical_or.reduce([a('random'+k)[:n]!=b('random'+k)[:n]for k in 'ABCD']))
    scores={k:(int(v.sum())+missing)/(n+missing)for k,v in changes.items()}
    return dict(common=n,missing=missing,distances=scores,first={k:first(v)for k,v in changes.items()},
           final=all(x['endpoint'].values())and x['terminal_equal'],by_group=x['groups'])
def report(key,tag):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(key)+'.json');s=read(p)
    must(s['analysis']==sha(Path(__file__))and sha(e/'基准'/(s['panel']+'.panel.json'))==s['extra_design'],'frozen inspection')
    panel=read(e/'基准'/(s['panel']+'.panel.json'))
    replay='roles'in s
    episodes={};pairs={};case_rows={}
    for g in panel['groups']:
        label=g['case'];source=e/'实验'/g['source']/'slot01/sample-000/actions.bin'
        commands=[r for r in s['jobs']if r[r.index('--case')+1]==label]
        expected=g['sequence']if replay else ['pace']
        indexed={}
        cohort=[]
        for cmd,arm in zip(commands,expected,strict=True):
            name=cmd[0];d=e/'实验'/name
            if replay:
                must(s['roles'][name]==arm and s['input_sha'][name]==sha(source),'fixed plan')
            v,t=inspect(e,d,arm,source,panel['cases'][label])
            indexed[name]=t;episodes[name]=v;cohort.append(v)
        for a,b in combinations(indexed,2):pairs[a+'~'+b]=compare_pair(indexed[a],indexed[b])
        if replay:case_rows[label]=block(cohort,pairs)
        print(label,list(round(v['speed'])for v in cohort),[(v['first_room2']or{}).get('index')for v in cohort],
              [v['progression']for v in cohort],sum(v['keys']['raw_released']for v in cohort))
    checks=sum(v0 for v in episodes.values()for k,v0 in v['keys'].items()if not k.startswith('raw_'))
    summary=aggregate(case_rows)if replay else {}
    output=e/'核验'/slug(tag);output.mkdir()
    save(output/'audit.json',dict(analysis=sha(Path(__file__)),spec=sha(p),runs=episodes,contrasts=pairs,per_start=case_rows,result=summary,
         unresolved=checks,scope='Engineering clock controls, not a scored task. Milestone and core projections do not establish complete equality.'))
    print('ACCOUNTED',len(episodes),sum(q['n']for q in episodes.values()),'unresolved input',checks)
    must(checks==0,'unexpected edge')

def block(rows,pairs):
    group={x:[v for v in rows if v['arm']==x]for x in ('pace','load','map')}
    must(all(len(a)==2 for a in group.values()),'two runs per cell')
    metrics=['speed','inclusive','game_speed','active_cpu','private','p99']
    geomeans={k:{j:statistics.geometric_mean(v[j]for v in values)for j in metrics}for k,values in group.items()}
    samples=defaultdict(list)
    for v,w in combinations(rows,2):
        key='/'.join(sorted([v['arm'],w['arm']]))
        samples[key].append(pairs[v['tag']+'~'+w['tag']]['distances'])
    data={k:{q:statistics.mean(z[q]for z in group0)for q in group0[0]}for k,group0 in samples.items()}
    deltas={}
    for part,base in [('map','load'),('map','pace'),('load','pace')]:
        mixed=data['/'.join(sorted((part,base)))]
        deltas[part+'_'+base]={k:mixed[k]-(data[part+'/'+part][k]+data[base+'/'+base][k])/2 for k in mixed}
    return dict(metric=geomeans,distance=data,excess=deltas)
def aggregate(cases):
    first_case=next(iter(cases.values()))
    ratios={};effects={}
    for key in first_case['excess']:
        x,y=key.split('_')
        ratios[key]={k:interval([v['metric'][x][k]/v['metric'][y][k]for v in cases.values()])for k in first_case['metric'][x]}
        effects[key]={k:seed_bootstrap([v['excess'][key][k]for v in cases.values()])for k in first_case['excess'][key]}
    return dict(ratios=ratios,excess=effects)
if __name__=='__main__':report(*sys.argv[1:3])
