"""Re-open actions, observed prefixes and accepted suffixes. No clients launched."""
from __future__ import annotations
import sys,gzip,json,collections,statistics,itertools,struct
from engine_run import *
from prefix_gate import IDMap,check_pair,compare
import numpy as np

def phase(slot,j,cut,n0):
    index='meter-%03d'%j
    count=0
    for suffix in ['.jsonl.gz','.suffix.jsonl.gz']:
        with gzip.open(slot/(index+suffix),'rb')as f:
            for line in f:
                row=json.loads(line)
                must(row['frame']==count,'state tick')
                count+=1
                yield row
        if suffix=='.jsonl.gz':must(count==cut,'prefix length')
    end=read(slot/('e%03d'%j)/'latest.json')
    must(n0==count==end['frame'],'terminal tick')
    yield end

def suffix_check(baseline,dev,j,cut,n):
    view=IDMap();raw=collections.Counter();timed=collections.Counter();earliest=None
    a=phase(baseline,0,cut,n);b=phase(dev,j,cut,n)
    for i,(x,y) in enumerate(itertools.zip_longest(a,b)):
        must(x is not None and y is not None,'matched duration')
        if i==0:ax=x['unityFrame'];ay=y['unityFrame']
        orig,drift=check_pair(x,y,view,ax,ay)
        if i>=cut:
            raw.update(orig);timed.update(drift)
            if drift and earliest is None:earliest=i
    return dict(first=earliest,raw=raw,mapped=timed)

def read_trial(d):
    session=read(d/'manifest.json');data=read(d/'branches.json');s=read(d/'safety.json')
    must(s['save_unchanged']and s['original_binaries_unchanged']and s['no_clients']and not s['faults'],'unsafe')
    seat=d/'slot01';ref=session.get('reference');root=(d.parent/slug(ref)/'slot01')if ref else seat
    cases=[];cut=data['cut'];q0=read(root/'e000/result.json')
    reference=(root/'e000/requested.bin').read_bytes()
    for j,arm in enumerate(data['coverage']):
        detail=read(seat/('e%03d'%j)/'decision.json')
        fresh=compare(seat,0,j,cut,reference=root)
        must(all(detail[k]==v for k,v in fresh.items()),'decision replay')
        must(detail['eligible']==arm['accepted']and bool(arm['suffix_frames'])==arm['accepted'],'wrong gate')
        raw=(seat/('e%03d'%j)/'requested.bin').read_bytes()
        must(raw[:4*cut]==reference[:4*cut]and hashlib.sha256(raw).hexdigest()==session['arms'][j]['sha'],'input audit')
        suffix=arm['suffix_frames'];cutoff=cut+suffix
        layout=(seat/('meter-%03d.layout'%j)).read_text(encoding='utf-8-sig').splitlines()[0].split()
        a=np.fromfile(seat/('meter-%03d.f64'%j),'<f8').reshape(-1,len(layout))
        must(len(a)==cutoff and np.array_equal(a[:,layout.index('held')],np.frombuffer(raw,dtype='<i4',count=cutoff)),'post gate input')
        type0='anchor'if not ref and not j else 'replay'if raw==reference else 'counterfactual'
        diff=None
        if suffix and type0!='anchor'and cutoff==q0['end']:
            diff=suffix_check(root,seat,j,cut,cutoff)
        item=dict(run=d.name,case=session['options']['case'],process='new'if ref else'warm'if j else'anchor',arm=arm['arm'],
            trial=type0,eligible=detail['eligible'],prefix=cut,extra=suffix,signals_match=detail['signals_equal'],
            first=detail['first_event'],fields=len(detail['semantic_difference']),duration_to_gate=arm['release_time'],
            process_to_gate=arm['release_time']+(data['startup'] if j==0 else 0.),check=arm['checking'],
            reset=arm['reset_seconds'],prefix_replay=arm['prefix_seconds'],suffix=arm['suffix_seconds'],decision_sha=sha(seat/('e%03d'%j)/'decision.json'),
            score_if_accepted=arm['endpoint']if arm['accepted']else None,suffix_check=diff)
        cases.append(item)
    return cases

def main(label,tags):
    q=envroot('SKUL_EVIDENCE');rows=[]
    for tag in tags:
        group=read_trial(q/'实验'/slug(tag));rows.extend(group)
        print(tag,len(group),sum(x['eligible']for x in group),sum(x['extra']for x in group))
    out=q/'核验'/slug(label);out.mkdir()
    save(out/'replay.json',dict(cases=rows,code=sha(Path(__file__)),utc=stamp()))
    print('PASS branch integrity',len(rows),'suppressed',sum(not q['eligible'] for q in rows))
if __name__=='__main__':main(sys.argv[1],sys.argv[2:])
