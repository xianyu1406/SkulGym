"""Post-qualification mechanism diagnostic on four previous development tapes.
Three factors: worker count, title clock and query implementation. Two exposures
per cell, randomized then reversed within a short, matched workload.
"""
from __future__ import annotations
from engine_run import *
from time_review import Trace,launch_record,tapetest
from evidence import paired
from contact_review import proof
from verify_queries import typed
from load_review import boot
from itertools import combinations,product
import random
import numpy as np

FACTORS=('one_worker','bounded_title','typed_query')
def plan(key,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    base=read(e/'基准/basis01.selection.json')
    must(time.time()<until<=time.time()+86400 and sha(d/'builds/candidate01/bin/SkulGym.dll')==base['binary'],'selection')
    inputs=read(e/'核验/confirm01/source_tapes.json')['entries'][:4]
    must([t['case']for t in inputs]==[f'reserve{i:02d}'for i in range(1,5)],'fixed order')
    jobs=[];labels={};engine=base['arms'][0]['build']
    rng=random.Random(7031401)
    for j,source in enumerate(inputs):
        keys=list(product([0,1],repeat=3));rng.shuffle(keys)
        order=keys+list(reversed(keys))
        for i,values in enumerate(order):
            w,b,q=values
            tag=slug(f'{key}_{j}_{i:02d}');settings=dict(base['arms'][0]['settings'])
            if b:settings.update(LAB_BOOT='bounded',LAB_BOOT_FIRST='30',LAB_BOOT_LAST='480')
            if q:settings.update(LAB_QUERY='guarded')
            recording=e/'实验'/source['source']/'slot01/actions.bin';must(sha(recording)==source['tape']and source['frames']>=1680,'tape')
            jobs.append([tag,'--build',engine,'--mode','full','--case',source['case'],'--frames','1680','--batch','420',
                '--tape','@runs/'+source['source']+'/slot01/actions.bin','--threads',str(w),'--extra',json.dumps(settings,separators=(',',':'))])
            labels[tag]=dict(block=j,round=i//8,settings=values,source=source['source'],tape=source['tape'])
    save(e/'work'/(slug(key)+'.json'),dict(issued=stamp(),until=until,labels=labels,driver=sha(here/'engine_run.py'),
        guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),versions={engine:base['binary']},design=sha(e/'基准/design02.json'),
        jobs=jobs,choice=sha(e/'基准/basis01.selection.json'),review=sha(Path(__file__)),factors=FACTORS,
        purpose='Exploratory only, first 4 existing development recordings. Report all 8 combinations of workers/title/query, 2 fresh processes each. Common observed prefix across 16 processes within each script, no substitution into the 24-start evaluation.'))
    print('FROZEN diagnostic',len(jobs))
def effects(by):
    keys=list(by)
    out={}
    for size in range(1,4):
        for selected in combinations(range(3),size):
            label='+'.join(FACTORS[i]for i in selected)
            weight=lambda k:math.prod(1 if k[i]else -1 for i in selected)
            d={}
            for value in by[keys[0]]:
                # Descriptive signed contrasts between the two half-designs.
                x=sum(weight(k)*by[k][value]for k in keys)/4
                if value.startswith('log_'):d[value[4:]+'_ratio']=math.exp(x)
                else:d[value+'_difference']=x
            out[label]=d
    return out

def review(key,output):
    e=envroot('SKUL_EVIDENCE');file=e/'work'/(slug(key)+'.json');spec=read(file);runs=[];blocks=[]
    for j in range(4):
        labels=[(k,m)for k,m in spec['labels'].items()if m['block']==j]
        grouped={};n=1680;before=set()
        for label,slot in labels:
            case=tuple(slot['settings'])
            d=e/'实验'/label;t=Trace(d/'slot01')
            report=read(d/'safety.json')
            must(report['save_unchanged']and report['original_binaries_unchanged']and report['no_clients']and not report['faults'],'shutdown')
            must(t.layout['workers']==(1 if case[0]else 31) and proof(t.slot)['complete'],'application')
            tape=d.parent/slot['source']/'slot01/actions.bin'
            tapetest(t,tape);must(sha(tape)==slot['tape'],'tape')
            v=launch_record(t);a=typed(t.slot,0)
            if case[2]:must(a and a['total']['faults']==0,'query')
            else:must(not a,'unexpected query')
            cold=boot(t.slot)if case[1]else None
            first=tuple(int(t('random'+k)[0])for k in 'ABCD');before.add(first)
            grouped.setdefault(case,[]).append(t);n=min(n,t.num)
            runs.append(dict(case=t.end['case'],label=label,factors=case,inputs=t.num,clock=t.end['wall'],hz=t.end['rate'],terminal=t.end['terminal'],
                      initial_clock=cold and cold['fixed'],ms99=v['p99_us']/1000,gate=a and a['total']))
        must(len(grouped)==8 and all(len(v)==2 for v in grouped.values()),'factor grid')
        means={};within={};cross={}
        for case,views in grouped.items():
            a,b=views
            for t in views:t.num=n;t.a=t.a[:n]
            pair=paired(a,b)
            means[case]=dict(log_rate=statistics.mean(math.log(n*t.frequency/(t('endstamp')[n-1]-t('stamp')[0]))for t in views),
                   log_start=statistics.mean(math.log(t.end['startup'])for t in views),
                   within_rng=pair['groups']['random']['changed']/n,within_core=pair['observations']['changed']/n,
                   within_harm=float(np.mean(np.abs(a('taken')-b('taken')))/max(a('hpmax')[0],1.)),
                   within_damage=float(np.mean(np.abs(a('damage')-b('damage')))/max(a('damage')[-1],b('damage')[-1],1.)))
            within[''.join(map(str,case))]=means[case]
        for axis,name in enumerate(FACTORS):
            pairs=[]
            for case,g1 in grouped.items():
                if case[axis]:continue
                other=tuple(int(i==axis)or x for i,x in enumerate(case))
                g2=grouped[other]
                rows=[paired(a,b)for a in g1 for b in g2]
                def distance(x):
                    between=statistics.mean((r['observations']if x=='core'else r['groups']['random'if x=='rng'else x])['changed']/n for r in rows)
                    own=(means[case]['within_'+x]+means[other]['within_'+x])/2
                    return dict(gap=between-own,between=between,own=own)
                pairs.append(dict(first=case,core=distance('core'),rng=distance('rng')))
            cross[name]=dict(cells=pairs,core=statistics.mean(x['core']['gap']for x in pairs),rng=statistics.mean(x['rng']['gap']for x in pairs))
        blocks.append(dict(block=j,common=n,distinct_rng=len(before),cell=within,effects=effects(means),cross=cross))
        print(j,n,len(before),[(k,round(v['core'],3))for k,v in cross.items()])
    summary={}
    for name in FACTORS:
        summary[name]=dict(common_rate_ratio=statistics.geometric_mean(b['effects'][name]['rate_ratio']for b in blocks),
              startup_ratio=statistics.geometric_mean(b['effects'][name]['start_ratio']for b in blocks),
              within_change=statistics.mean(b['effects'][name]['within_core_difference']for b in blocks),
              extra_distance=statistics.mean(b['cross'][name]['core']for b in blocks),
              extra_rng=statistics.mean(b['cross'][name]['rng']for b in blocks))
    out=e/'核验'/slug(output);out.mkdir()
    save(out/'decomposition.json',dict(summary=summary,records=runs,blocks=blocks,protocol=sha(file),method=sha(Path(__file__))))
    print('PASS factor study',summary)
if __name__=='__main__':review(*sys.argv[1:3])
