"""Post-registration diagnostics. Keep the primary padded score unchanged.
Separate missing tail, actual disagreements and fixed-length common prefixes.
The 6 pair distances for one scenario are dependent and always sampled together.
"""
from __future__ import annotations
from engine_run import *
from confirm_review import summarized,effect
from time_review import Trace,paired
from collections import Counter
import copy
import numpy as np

def run(name,label):
    root=envroot('SKUL_EVIDENCE');source=root/'核验'/slug(name)/'paired.json'
    q=read(source);common_blocks=[];outcomes=[];details=[]
    pairs=[('aa','a1','a2'),('bb','b1','b2'),('a1b1','a1','b1'),('a1b2','a1','b2'),('a2b1','a2','b1'),('a2b2','a2','b2')]
    counts={'aa':Counter(),'bb':Counter(),'ab':Counter()}
    for block,orig in zip(q['blocks'],q['pairs'],strict=True):
        case=block['case'];n=block['common']
        records={r['arm']:Trace(root/'实验'/r['tag']/'slot01')for r in q['items'] if r['case']==case}
        trimmed={a:copy.copy(x)for a,x in records.items()}
        for v in trimmed.values():
            v.num=n;v.a=v.a[:n]
        first={};decomposed={};shared={};reached={}
        intensity=None
        for tag,l,r in pairs:
            a,b=records[l],records[r];intensity=a.spec['case']['type']
            raw=paired(a,b);info=orig[tag];tail=1-info['coverage']
            must(raw['common']==info['common']and min(a.num,b.num)>=n,'exposure')
            d={'missing':tail}
            for field in ('observable_drift','physics','combat','random','inventory','position','health','room','damage_scaled','hp_scaled','taken_scaled'):
                raw_plus=float(info[field])
                d[field+'_padded']=raw_plus
                d[field+'_observed_portion']=raw_plus-tail
                d[field+'_available']=(raw_plus-tail)/info['coverage']
                must(-1e-12<=d[field+'_available']<=1+1e-12,'scale')
            decomposed[tag]=d
            shared[tag]=summarized(trimmed[l],trimmed[r])
            bins=counts[tag if len(tag)==2 else'ab']
            bins['pairs']+=1;bins['observed_intervals']+=raw['common']
            bins['fixed_different_intervals']+=raw['groups']['physics']['changed']
            bins['variable_length_pairs']+=int(a.num!=b.num)
            bins['same_all_observed_ticks']+=int(raw['observations']['changed']==0)
            bins['same_core_and_length']+=int(raw['observations']['changed']==0 and a.num==b.num)
            first[tag]=dict(fields={k:v['first']for k,v in raw['groups'].items()},
                 same_observed=raw['observations']['changed']==0,lengths=[a.num,b.num],
                 fixed_diff=raw['groups']['physics']['changed'],common=raw['common'])
        details.append(dict(case=case,scope=intensity,common=n,pairs=first))
        common_blocks.append(shared);outcomes.append(decomposed)
    def analyze(section,keys):
        return {k:effect(section,k)for k in sorted(keys)}
    by={}
    for kind in sorted(set(r['scope']for r in details)|{'all'}):
        ix=[j for j,d in enumerate(details)if kind=='all'or d['scope']==kind]
        ref=[common_blocks[i]for i in ix];re=[outcomes[i]for i in ix]
        fields=['observable_drift','physics','random','position','combat','health','inventory','room','damage_scaled','taken_scaled','hp_scaled']
        by[kind]=dict(starts=len(ix),common_inputs=sum(details[i]['common']for i in ix),
            exact_groups=sum(all(p['same_observed']and p['lengths'][0]==p['lengths'][1]for p in details[i]['pairs'].values())for i in ix),
            four_way=analyze(ref,fields),parts=analyze(re,list(re[0]['aa'])))
        print(kind,len(ix),'exact groups',by[kind]['exact_groups'],'four-way overlap',by[kind]['common_inputs'])
        for k in ['physics','observable_drift','damage_scaled']:
            print(k,'padded, tail, common part, four-way',
              [round(by[kind]['parts'][f]['ab_minus_within']['mean'],6)for f in (k+'_padded','missing',k+'_observed_portion')],
              round(by[kind]['four_way'][k]['ab_minus_within']['mean'],6))
    out=root/'核验'/(slug(label)+'.json')
    save(out,dict(inputs=sha(source),code=sha(Path(__file__)),counts=counts,groups=by,starts=details,
        note='Post hoc sensitivity only. Missing suffix is always the maximum disagreement in the original metric; compare also measured common inputs. This does not replace the preregistered score.'))
    print('PASS visible exposure partition',counts)
if __name__=='__main__':run(*sys.argv[1:3])
