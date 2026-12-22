"""Analyze between-launch deviations against unmodified within-arm replicates."""
from fidelity import *
from summary_table import export
from engine_run import envroot
def summarized(a,b):
    m=endogenous(a,b);n=m['common']
    checks=m['commands']
    q=dict(first_mismatch=m['observations']['first'],common=n,coverage=m['coverage'],endpoint_disagreements=sum(1 for v in m['endpoint'].values() if not v),
           terminal_disagreement=1.-int(m['terminal_equal']),observable_drift=1.-m['observations']['exact_fraction']*m['coverage'])
    for group,d in m['groups'].items():q[group]=d['penalized']
    for k,v in m['normalized'].items():q[k+'_scaled']=v['penalized']
    must(all(checks[k]['changed']==0 for k in ('mask','held','sampled')),'same command mismatch')
    return q
def contrast(same_a,same_b,cross):
    both=(same_a+same_b)*.5
    return dict(aa=same_a,bb=same_b,ab=cross,ab_minus_aa=cross-same_a,ab_minus_within=cross-both)
def effect(blocks,field):
    # Three possible within-vs-between splits of four launches; label reversal
    # does not change distances. Tests assume exchangeability within a block.
    prior=[];samples=[]
    for vals in blocks:
        scores=[(vals[x][field]+vals[y][field])*.5 for x,y in [('aa','bb'),('a1b1','a2b2'),('a2b1','a1b2')]]
        prior.append(contrast(vals['aa'][field],vals['bb'][field],(scores[1]+scores[2])*.5))
        samples.append([sum(scores)*.5-1.5*u for u in scores])
    out={k:seed_bootstrap([m[k]for m in prior])for k in prior[0]}
    rng=np.random.default_rng(902142)
    idx=rng.integers(0,3,(40000,len(prior)))
    test=np.array(samples)[np.arange(len(prior)),idx].mean(axis=1)
    out['exploratory_exchangeability_p']=(1+int((np.abs(test)>=abs(out['ab_minus_within']['mean'])-1e-12).sum()))/(1+len(test))
    return out
def read_panel(root,key):
    art=root/'核验'/key;plan=read(root/'work'/(key+'.json'));src=read(art/'source_tapes.json')
    must(sha(art/'source_tapes.json')==plan['inputs'],'manifest')
    brief={};entries=[];blocks=[];results=[];unconfirmed=[];endpoints=Counter()
    for i,case in enumerate(src['entries']):
        tags={v:key+'_'+str(i+1).zfill(2)+v for v in ('a1','a2','b1','b2')}
        if not all((root/'实验'/t/'timing.json').is_file()for t in tags.values()):
            unconfirmed.append(case['case']);continue
        episodes={};records={}
        script=root/'实验'/case['source']/'slot01/actions.bin'
        must(sha(script)==case['tape'],'tape version')
        for k,tag in tags.items():
            location=root/'实验'/tag;q=result(location)
            a=Trace(location/'slot01');check=tapetest(a,script)
            safety=read(location/'safety.json')
            must(safety['no_clients']and safety['save_unchanged']and safety['original_binaries_unchanged']and not safety['faults'],'quarantine')
            must(safety['resources']==sha(location/'resources.jsonl'),'lost resource history')
            receipt=read(root/'work'/(key+'-receipts')/(tag+'.json'))
            must(receipt['exit']==0 and all(sha(location/k)==v for k,v in receipt['hashes'].items()),'receipt mismatch')
            m=q['content'][0]
            must(a.spec['options']['case']==case['case']and m['layout']['workers']==(31 if k[0]=='a'else 1),'arm label')
            must(sha(location/'slot01/start.json')==case['profile'],'start profile')
            must(not any(check[field]for field in ('held_errors','unread','bind_errors','sensor_errors','gaps','game_time_errors')),'execution mismatch '+tag)
            episodes[k]=a
            records[k]=dict(active=q['rate'],cold=q['cold_rate'],cpu=m['cpu_10k'],phase_us=m['wall_us'],
                p95=m['timing']['interval']['p95'],p99=m['timing']['interval']['p99'],opening=m['startup'],reset=m['reset'],
                private=q['resource']['peak_private']['1'],frames=a.num,fixed=check['fixed_steps'])
            entries.append(dict(case=case['case'],arm=k,terminal=a.end['terminal'],**records[k]))
            endpoints[k[0]+'_'+a.end['terminal']]+=1
        vs={k:summarized(episodes[l],episodes[r])for k,l,r in [
            ('aa','a1','a2'),('bb','b1','b2'),('a1b1','a1','b1'),('a2b2','a2','b2'),('a2b1','a2','b1'),('a1b2','a1','b2')]}
        blocks.append(vs);n=min(x.num for x in episodes.values())
        for role,a in episodes.items():
            # Interval from first decision to final controlled observation. Excludes
            # the post-batch response, so distinguish from the complete active wall rate.
            period=(a('endstamp')[n-1]-a('stamp')[0])/a.frequency
            records[role]['common_rate']=n/period
            record=next(r for r in entries if r['case']==case['case'] and r['arm']==role)
            record.update(common_seconds=period,common_rate=n/period,script_frames=case['frames'])
        ratios={k:math.sqrt((records['b1'][k]*records['b2'][k])/(records['a1'][k]*records['a2'][k]))
                for k in ('active','cold','cpu','phase_us','p95','p99','private','common_rate','opening','reset')}
        results.append(dict(case=case['case'],common=n,ratios=ratios,pairs=vs))
    must(blocks,'no cohorts')
    brief['missing']=unconfirmed;brief['starts']=len(blocks);brief['observations']=len(entries);brief['endpoints']=dict(endpoints)
    brief['performance']={}
    for k in results[0]['ratios']:
        s=seed_bootstrap([math.log(x['ratios'][k])for x in results])
        brief['performance'][k]=dict(geometric_ratio=math.exp(s['mean']),interval=[math.exp(v) for v in s['interval']]if s['interval']else None,
             above_one=sum(x['ratios'][k]>1 for x in results))
    brief['outcomes']={k:effect(blocks,k)for k in blocks[0]['aa'] if k not in ('first_mismatch','common','coverage')}
    brief['arm_medians']={a:{k:statistics.median(r[k]for r in entries if r['arm'][0]==a)for k in ('active','cold','cpu','phase_us','p95','p99','private','opening','reset')}for a in ('a','b')}
    brief['actual_inputs']=sum(r['frames']for r in entries)
    brief['shorter_any']=sum(o['common']<next(c['frames']for c in src['entries']if c['case']==o['case'])for o in results)
    return brief,dict(records=entries,paired=results)
if __name__=='__main__':
    root=envroot('SKUL_EVIDENCE');key=sys.argv[1];out=root/'核验'/key
    summary,pairs=read_panel(root,key)
    print('PASS coverage',summary['starts'],summary['actual_inputs'],summary['shorter_any'],summary['endpoints'])
    print('FPS',summary['performance']['active'])
    for k in ('observable_drift','terminal_disagreement','damage_scaled','physics','random'):
        r=summary['outcomes'][k]
        print(k,'AA',round(r['aa']['mean'],4),'AB',round(r['ab']['mean'],4),'difference',r['ab_minus_aa']['interval'])
    if not summary['missing']:
        for name,q in [('paired.json',pairs),('effects.json',summary)]:
            dest=out/name
            if dest.exists():must(read(dest)==q,'repeat exactly')
            else:save(dest,q)
    else:print('PARTIAL no final report')
