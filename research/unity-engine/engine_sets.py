"""Independent shutdown, active overlap and fidelity checks for fixed Unity loads."""
from engine_bench import *
from evidence import readrows
import statistics

def group_id(r):
    return hashlib.sha256(json.dumps(signature(r),sort_keys=True,ensure_ascii=True).encode()).hexdigest()
def metrics(entries):
    def sumv(k):return sum(a[k]for a in entries)
    elapsed=sumv('active');cold=sumv('inclusive');n=sumv('inputs');width=entries[0]['slots']
    must(all(x['slots']==width and x['callbacks']==x['inputs']for x in entries),'profile mixing')
    def g0(field):return sumv(field)/len(entries)
    return dict(groups=len(entries),clients=len(entries)*width,inputs=n,steps=sumv('steps'),callbacks=sumv('callbacks'),
            active=elapsed,inclusive=cold,hz=n/elapsed,cold=n/cold,game=sum(t['game_rate']*t['active']for t in entries)/elapsed,
            overlap=sum(t['overlap']*t['active']for t in entries)/elapsed,
            cpu=10000*sum(u['cpu']for v in entries for u in v['lanes'])/n,
            min_hz=min(v['rate']for v in entries),max_hz=max(v['rate']for v in entries),
            peak=max(v['peak']for v in entries),group_peak=max(v['aggregate_peak']for v in entries),
            p95=median(v['p95']for v in entries),p99=median(v['p99']for v in entries),
            min_commit=min(v['reserve']['available']for v in entries),min_free=min(v['reserve']['free']for v in entries),
            min_disk=min(v['reserve']['system_disk']for v in entries),min_vram=min(v['reserve']['gpu_free']for v in entries))
def review(name,output=None):
    e,p,s,_,book=sources(name,0)
    must(s['methods']==methods(),'source drift')
    results=[];traces=defaultdict(list);groups=defaultdict(list);runs=[];raw=[]
    for i,r in enumerate(s['schedule']):
        k=r['label'];v=examine(name,i);receipt=book/(k+'.verified.json')
        must(json.loads(json.dumps(v,allow_nan=False))==read(receipt),'repeat extraction')
        q=v['results'];folder=e/'实验'/k
        digest=group_id(r)
        runs.append(dict(label=k,signature=signature(r),condition=digest,width=r['slots'],sha=sha(receipt),profile=r['case'],
          active=q['active'],inclusive=q['inclusive'],dispatch=v['launch_s'],ready=v['setup'],measurements=q,
          against_reference=v['against_reference']))
        for j in range(r['slots']):
            t=Trace(folder/('slot%02d'%(j+1)))
            traces[r['case']].append((i,j,digest,t))
        groups[digest,r['slots']].append(q)
    by_case={}
    for case,series in traces.items():
        pairs=[]
        for (i,j,g,a),(k,l,f,b)in combinations(series,2):
            c=projection(a,b);pairs.append(dict(left=[i,j+1],right=[k,l+1],same_setting=g==f,**c))
        refs=[q for col in runs if col['profile']==case for q in col['against_reference']]
        by_case[case]=dict(inputs=sum(t.num for _,_,_,t in series),clients=len(series),
            within_study_matches=sum(row['equivalent']for row in pairs),comparisons=len(pairs),
            matched_reference=sum(v['equivalent']for v in refs),
            complete=all(t.num==s['tapes'][case]['frames']for _,_,_,t in series),
            all_matched=all(row['equivalent']for row in pairs+refs),
            mismatches=[row for row in pairs if not row['equivalent']],
            differences_among_matching=Counter({z:sum(row['other'].get(z,0)for row in pairs if row['equivalent'])for z in ('inputRepeat','inputDouble','inputClear','globalDt','actualFixedTime')}))
    for (key,n),jobs in groups.items():
        spec=next(v['signature']for v in runs if v['condition']==key)
        case=spec['case'];a=metrics(jobs)
        valid=by_case[case]['complete']and by_case[case]['all_matched']
        results.append(dict(condition=key,signature=spec,slots=n,metrics=a,comparable=valid))
        print(case,spec['build'],spec['setting'],spec['placement'],spec['threads'],'boot',spec['depth'],'n',n,'checked',valid,
              *[round(a[k],2)for k in ('hz','cold','game','cpu','p99','peak','group_peak','overlap','min_commit')])
    summary=dict(method=sha(Path(__file__)),study=name,protocol=sha(p),engine=s['engine'],binaries=s['binaries'],
        cases=by_case,runs=runs,groups=results,approved_for_comparison=all(q['comparable']for q in results),
        note='Every cohort and divergent observation is retained. Rates in divergent scenes are diagnostics only. Comparison requires full input, callback, key and projected state consistency between all sessions and with the fixed reference. Raw absolute time origins are diagnostic.')
    save(e/'核验'/(slug(output or name+'_report')+'.json'),summary)
    return summary
def envelope(names,query):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');samples=[];files={};sig=signature(query);ids=set()
    for name in names:
        f=e/'核验'/(slug(name)+'_report.json');a=read(f);files[f.stem]=sha(f)
        p=e/'work'/(a['study']+'.json');s=read(p)
        must(a['protocol']==sha(p)and a['method']==sha(Path(__file__))and s['methods']==methods()and
             len(a['runs'])==len(s['schedule']),'source')
        for r in a['runs']:
            if r['signature']!=sig:continue
            case=sig['case'];k=r['label']
            must(a['cases'][case]['complete']and a['cases'][case]['all_matched']and k not in ids,'eligibility')
            h=e/'work'/(a['study']+'-receipts')/(k+'.verified.json')
            must(sha(h)==r['sha']and r['measurements']['peak']==read(h)['results']['peak']and
                 s['tapes'][case]==donor(case)and s['binaries'][sig['build']]==sha(d/'builds'/sig['build']/'bin/SkulGym.dll')and
                 s['engine']==sha(d/'content/UnityPlayer.dll'),'verified')
            ids.add(k);samples.append(dict(peak=r['measurements']['peak'],slots=r['width'],certificate=sha(h)))
    must(len(samples)>=4,'fewer than four independent cold groups')
    peak=max(z['peak']for z in samples)
    return dict(engine=sha(d/'content/UnityPlayer.dll'),program=sha(d/'builds'/sig['build']/'bin/SkulGym.dll'),
       donor=donor(sig['case']),files=files,samples=samples,guard=dataclasses.asdict(solution(peak)),
       method=sha(here/'engine_bench.py'),signature=sig)
if __name__=='__main__':review(sys.argv[1])
