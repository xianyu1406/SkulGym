"""Assemble audited counters after uninterrupted or paged reads of the same sealed cohort.
Require agreement with the independently published legacy subset and every known missing tail.
"""
from streaming_delivery import *
from collections import Counter
def fold(rows,source):
    episodes={};checks=Counter();t=Counter();fail=Counter();events=Counter();lost=[];notes={}
    for row in rows:
        label=slug(row['tag']);receipt=source(label,row)
        num=int(row['frames'])if row['status']in ('completed','gated','native','scratch')else 0
        t['framed']+=num;covered=part=0;cases={}
        for rel,v in sorted(receipt.items()):
            r=v['basic'];cases[rel]=r;h=v['history'];n=r['n']
            checks['traces']+=1;checks['observed']+=n;checks['complete']+=int(r['complete'])
            if r.get('verified_actions'):checks['also_file']+=n
            t['metered']+=n
            if num:covered+=n
            else:part+=n
            fail.update(r['errors'])
            if r['complete']:t['raw_complete']+=n;checks['checked_frames']+=n
            elif num:t['not_raw_complete']+=n
            if n and h['native_history']:t['with_history_probe']+=n
            if n and(h['native_history']or not r['complete']):
                events.update(h['counts'])
                if not r['complete']or h['counts'].get('native_conflict'):notes[label+'/'+rel]=dict(n=n,complete_series=bool(num),adjacent_pass=r['complete'],**h)
        if cases:episodes[label]=cases
        if num:
            if cases:must(covered==num,'extent '+label)
            else:
                lost.append(dict(name=label,frames=num,mode=row['mode']))
                t['unobserved']+=num
        t['partial']+=part
    must(t['metered']==checks['observed']==t['framed']+t['partial']-t['unobserved'],'frames charged')
    must(events['adjacent']==events['unresolved_edge']+events['with_native_clear'],'distinct events')
    return dict(counts=checks,episodes=episodes,totals=t,errors=fail,edge_frames=events,notable=notes,no_meter=lost)
def finish(cut,cache,out,rollup,earlier,prior,prior_rollup):
    e=envroot('SKUL_EVIDENCE');hold=envroot('SKUL_LAB');g=Gate(e,hold)
    g.ensure()
    folder=e/'核验'/slug(cache);fingerprints={};items={}
    program={k:sha(here/k)for k in ('streaming_delivery.py','key_review.py','delivery_audit.py')}
    def read_cache(key,row):
        g.ensure()
        if key in items:return items[key]
        file=folder/(key+'.json');root=e/'实验'/key
        x=read(file)
        must(x['safety']==row['safety']==sha(root/'safety.json')and x['version']==program,'inputs')
        fingerprints[key]=sha(file)
        actual={p.relative_to(root).as_posix():p for p in root.glob('slot*/meter-*.f64')}
        must(set(actual)==set(x['items']),'added or removed trace')
        for rel,v in x['items'].items():
            p=actual[rel];d=p.parent;s=v['seal']
            must(identity(p)==s['identity']and sha(p.with_suffix('.layout'))==s['layout'],'trace changed')
            if not v['basic']['n']:continue
            j=int(p.stem.split('-')[1]);sub=d/('e%03d'%j);entry=sub/'entry.json'
            if not entry.exists():entry=d/'entry.json'
            must(s['prior']==(sha(entry)if entry.exists()else None),'prior')
            tail=sub/'result.json'
            if not tail.exists():tail=root/'micro.json'
            must(s.get('endpoint')==(sha(tail)if tail.exists()else None),'new terminal')
            name=v['basic'].get('verified_actions')
            if name:
                original=d/name
                with original.open('rb')as f:data=f.read(4*v['basic']['n'])
                must(s['stored']==hashlib.sha256(data).hexdigest(),'recorded commands changed')
        items[key]=x['items']
        return items[key]
    x=fold(read_rows(e,cut),read_cache)
    previous=fold(read_rows(e,earlier),read_cache)
    y=e/'核验'/slug(prior)
    tests=read(e/'核验'/(slug(prior_rollup)+'.json'))
    must(previous['episodes']==read(y/'per-episode.json'),'independent traces')
    for k in ('totals','edge_frames','notable'):must(previous[k]==tests[k],'edge reproduction '+k)
    must(previous['errors']==tests['raw_fields'],'edge totals')
    source=e/'成本'/slug(cut);outputs=e/'核验'/slug(out)
    g.ensure();outputs.mkdir()
    save(outputs/'verification.json',dict(receipts=fingerprints,ledger=cut,independent_comparison=earlier,
        previous_attempts_with_meter=len(previous['episodes']),previous_traces=previous['counts']['traces'],
        attempts_with_meter=len(x['episodes']),traces=x['counts']['traces'],
        prior_reference=sha(y/'per-episode.json'),code=program,reader=sha(Path(__file__)),resource=g.status()))
    save(outputs/'per-episode.json',x['episodes'])
    save(outputs/'coverage.json',dict(ledger=cut,counts=x['counts'],errors=x['errors'],no_meter=x['no_meter'],
        unmetered=x['totals']['unobserved'],cost_ledger=sha(source/'attempts.csv'),code=sha(Path(__file__))))
    save(e/'核验'/(slug(rollup)+'.json'),dict(totals=x['totals'],raw_fields=x['errors'],edge_frames=x['edge_frames'],
        notable=x['notable'],source=sha(Path(__file__)),delivery=sha(outputs/'per-episode.json'),cost=sha(source/'summary.json'),
        limits='Chunked read-only scans include real input readbacks and a separate predecessor test. The legacy prefix was cross-checked in full. No unobserved historical pulse is approved.'))
    print('SEALED ROLLUP',dict(x['totals']),dict(x['edge_frames']),dict(x['errors']))
if __name__=='__main__':finish(*sys.argv[1:8])
