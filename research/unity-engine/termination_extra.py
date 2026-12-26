"""Complete only unissued concurrent shutdown observations after resource recovery.
Never relabel a played trajectory or combine a held preflight with an application failure.
"""
from engine_run import *
from collections import Counter
from termination_review import counts,observe
import copy

def missing(e,spec,report):
    p=e/'work'/(slug(spec)+'.json');s=read(p);f=e/'核验'/(slug(report)+'.json');v=read(f)
    must(sha(p)==v['protocol']and len(v['reports'])==2 and len(v['blocked'])==2,'two blocked launches')
    must(all(x['n']==1 and not x['flagged']for x in v['reports'])and
        all(x['n']==2 and x['reason']in ('matching allocation held','insufficient stable headroom')for x in v['blocked']),'unissued only')
    blocked=[x['tag']for x in v['blocked']];absent=[]
    for i,j in enumerate(s['jobs']):
        label=j[0]
        if label not in blocked:continue
        proof=e/'work'/(spec+'-decisions')/(label+'.json');r=read(proof)
        must(r['eligibility']!='ok'and 'batch'not in r and r['source']==sha(p)and not(e/'实验'/label).exists(),'no game delivery')
        absent.append((i,sha(proof)))
    must([s['jobs'][i][0]for i,d in absent]==blocked,'same order')
    return s,absent,sha(f)

def plan(spec,report,key):
    e=envroot('SKUL_EVIDENCE')
    s,parts,source=missing(e,spec,report)
    must(time.time()<s['until']and all(sha(here/n)==v for n,v in s['audit'].items()),'same measurement')
    data=copy.deepcopy(s);jobs=[];allocation=[];correspondence={}
    for i,proof in parts:
        label=slug(f'{key}_{i:02d}_w2');j=s['jobs'][i];jobs.append([label,*j[1:]]);allocation.append(s['allocation'][i])
        correspondence[label]=dict(original=j[0],decision=proof)
        must(not(e/'实验'/label).exists(),'new name')
    data.update(jobs=jobs,allocation=allocation,roles={j[0]:'2'for j in jobs},issued=stamp(),prior=spec,phase='closure',
        correspondence=correspondence,previous=dict(study=report,identity=source),
        purpose='Two original unissued observations only. Different timing, same settings. No speed or adoption claims.')
    data['audit']['termination_extra.py']=sha(Path(__file__))
    save(e/'work'/(slug(key)+'.json'),data)
    print('CLOSING CONTINUATION',len(jobs),[x[0]for x in jobs])

def combine(key,report,old,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(key)+'.json');s=read(p);f=e/'核验'/(slug(report)+'.json');r=read(f)
    op=e/'核验'/(slug(old)+'.json');before=read(op)
    original,missing_ids,pr=missing(e,s['prior'],s['previous']['study'])
    must(pr==s['previous']['identity']==before['source']and sha(p)==r['protocol']and
         all(sha(here/k)==x for k,x in s['audit'].items()),'provenance')
    for i,(idx,stamp0)in enumerate(missing_ids):
        new=s['jobs'][i];previous=original['jobs'][idx]
        must(new[1:]==previous[1:]and s['correspondence'][new[0]]==dict(original=previous[0],decision=stamp0),'original assignment')
    later=[]
    for v in r['reports']:
        for row in v['rows']:
            item=observe(e/'实验'/v['tag']/('slot%02d'%row['slot']))
            must(item['digest']==row['log']and item['completed']==1,'new terminal')
            later.append(item)
    data=copy.deepcopy(before['data']);early=data['marked']['records']
    all0=early+later
    data['marked']=dict(total=counts(all0),single=counts(early),dual=counts(later),records=all0)
    summary=dict(provenance=sha(op),source=sha(f),protocol=sha(p),data=data,issued_later=[z['name']+'/'+z['slot']for z in later],
                valid=len(all0)==6 and all(z['report']['bounded']for z in all0),
                scope='Only the two held allocations were eligible. Do not compare timing or infer earlier log order.',code=sha(Path(__file__)))
    save(e/'核验'/(slug(out)+'.json'),summary)
    print('EXTENDED',summary['valid'],data['marked']['total'])
if __name__=='__main__':combine(*sys.argv[1:5])
