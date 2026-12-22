"""Paired engineering replays. Group by independently started scenario, never by frame."""
from confirm_review import effect,summarized
from time_review import *
from contact_review import proof
from engine_run import stamp
from collections import Counter,defaultdict

def interval(values):
    x=[math.log(v)for v in values]
    z=seed_bootstrap(x)
    return dict(estimate=math.exp(z['mean']),interval=[math.exp(v)for v in z['interval']]if z['interval']else None,n=len(x),gt1=sum(v>0 for v in x))

def audit_series(root,key,output):
    tx=read(root/'work'/(slug(key)+'.json'));log=root/'work'/(key+'-receipts')
    must(read(log/'protocol.json')['protocol']==sha(root/'work'/(key+'.json')),'protocol')
    info=[];items=[];pairs=[];arm=defaultdict(list)
    source=root/'实验'
    for j,case in enumerate(tx['blocks']):
        tag=key+'_'+str(j+1).zfill(2);loaded={}
        recording=source/case['source']/'slot01'
        must(sha(recording/'actions.bin')==case['sha']and sha(recording/'start.json')==case['start'],'source change')
        for role in case['order']:
            d=source/(tag+role);slot=d/'slot01';r=read(log/(d.name+'.json'))
            must(r['exit']==0 and all(sha(d/k)==v for k,v in r['hashes'].items()),'client run')
            s=read(d/'safety.json');must(not s['faults']and s['no_clients']and s['save_unchanged']and s['original_binaries_unchanged'],'shutdown')
            must(s['resources']==sha(d/'resources.jsonl')and read(d/'preflight.json')['driver']==tx['driver'],'metadata')
            v=Trace(slot);expected=tx['conditions'][int(role[0]=='b')]
            opt=v.spec['options']
            must(sha(slot/'start.json')==case['start']and v.spec['case']==read(recording.parent/'manifest.json')['case'],'start')
            must(read(slot/'admission.json')['dll']==tx['versions'][expected['build']]and opt['threads']==expected['jobs']and opt['extra']==expected['settings'],'variant')
            tapetest(v,recording/'actions.bin');facts=launch_record(v);f=v.facts();q=result(d)
            cb=proof(slot)if expected['settings'].get('LAB_CALLBACKS')=='1'else {}
            if cb:must(cb['complete']and cb['frames']==v.num,'end-of-frame callback')
            gate=table(slot/'sentinel-000.tsv')
            query=table(slot/'query-outcome-000.tsv')
            stats=dict(active=q['rate'],cold=q['cold_rate'],cpu=f['cpu_10k'],private=q['resource']['peak_private']['1'],
                  p95=f['timing']['interval']['p95'],p99=f['timing']['interval']['p99'],mean=f['wall_us'],
                  init=f['startup'],reset=f['reset'],logic=facts['logic_rate'],sensors=f['timing']['observe']['mean'],
                  decide=f['timing']['decide']['mean'],refresh=f.get('slices',{}).get('refresh',{}).get('mean',0))
            row=dict(tag=d.name,case=case['case'],arm=role,frames=v.num,terminal=f['end'],gate=gate,query=query,
                     gc=f.get('gc'),step=facts['step'],events=facts['endpoint'],checks=f['checks'],callback=cb,measure=stats)
            loaded[role]=(v,row);items.append(row);arm[role[0]].append(row)
        n=min(t.num for t,_ in loaded.values())
        for v,m in loaded.values():
            m['measure']['common']=n*v.frequency/(v('endstamp')[n-1]-v('stamp')[0])
        dist={k:summarized(loaded[a][0],loaded[b][0])for k,a,b in [('aa','a1','a2'),('bb','b1','b2'),('a1b1','a1','b1'),('a2b2','a2','b2'),('a2b1','a2','b1'),('a1b2','a1','b2')]}
        pairs.append(dist)
        means={role:{k:statistics.geometric_mean(loaded[role+i][1]['measure'][k]for i in '12') for k in stats if all(q['measure'][k]>0 for _,q in loaded.values())} for role in 'ab'}
        info.append(dict(case=case['case'],budget=case['frames'],common=n,means=means,
                    ratio={k:means['b'][k]/means['a'][k]for k in means['b']}))
        print(tag,case['case'],n,*(round(means[role]['active'],2)for role in 'ab'),round(info[-1]['ratio']['active'],3))
    common=set.intersection(*(set(b['ratio'])for b in info))
    summary0=dict(protocol=sha(root/'work'/(key+'.json')),cases=len(info),launches=len(items),frames=sum(v['frames']for v in items),
       early=sum(v['common']<v['budget']for v in info),ratios={k:interval([v['ratio'][k] for v in info])for k in sorted(common)},
       medians={role:{k:statistics.median(v['measure'][k]for v in group)for k in sorted(common)}for role,group in arm.items()},
       term={role:Counter(v['terminal']for v in group)for role,group in arm.items()},
       drift={k:effect(pairs,k)for k in pairs[0]['aa']if k not in ('first_mismatch','common','coverage')},
       validation={role:{kind:{k:sum(v[kind].get(k,0)for v in group)for k in sorted({x for v in group for x,q in v[kind].items()if type(q)is int})}for kind in ('gate','query')}for role,group in arm.items()})
    folder=root/'核验'/slug(output);folder.mkdir()
    save(folder/'paired.json',dict(blocks=info,items=items,pairs=pairs));save(folder/'summary.json',summary0)
    print('PASS blocks',summary0['cases'],summary0['frames'],summary0['ratios']['active'],summary0['validation'])
if __name__=='__main__':audit_series(envroot('SKUL_EVIDENCE'),*sys.argv[1:3])
