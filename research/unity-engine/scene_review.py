"""Scene delivery diagnostics. Isolate wall-time saves from different amounts of game work."""
from scene_delivery import *
from scene_trace import verify as parse, state, first_difference
from transition_review import intervals
from route_prefix import compare,at_prefix
from engine_only_review import projection
from statistics import median,geometric_mean
import csv

def extract(t,arm):
    f=t.slot/'scene-delivery.bin'
    info,frames=parse(f.read_bytes(),arm=='passive')
    count=info['n'];must(count==t.num,'receipt length')
    def col(name):return np.array([getattr(r,name) for r in frames])
    for k,s in [('unity','frame'),('fixed','fixed'),('time64','time'),('fixed64','physical'),
                ('randomA','a'),('randomB','b'),('randomC','c'),('randomD','d')]:
        must(np.array_equal(t(k),col(s)),'pre-input '+k)
    clock=t.slot/'transitions-000.tsv';g=intervals(clock,t)
    with clock.open(encoding='utf-8-sig')as h:
        counts=list(csv.DictReader(h,delimiter='\t'))
    flags=np.repeat([int(r['flags'])for r in counts],[int(r['until'])-int(r['from'])for r in counts])
    must(np.array_equal(flags,col('frozen')+2*(col('loads')>0)+4*col('missing')),'two readiness observations')
    ports=[z for z in info['loads']if not z['right_censored']]
    total=sum(v['elapsed']for v in ports)
    must(0<=total<=t.end['wall']+.01,'interval containment')
    cap=np.array([q.ticks for q in frames])
    p=np.diff(cap)/info['frequency']*1e6
    return dict(**info,identity=sha(f),periods=sha(clock),exact_observations=count,ready_intervals=len(ports),
                delay=g['delay_s'],unavailable_s=total,missing_frames=g['phase_ticks']['map_unavailable'],
                gap_p99_us=float(np.percentile(p,99)),largest_us=float(np.max(p)))

def summarize(rows,trial):
    intervention=trial['intervention'];armed=intervention!='survey'
    baseline=[x for x in rows if x['arm']=='passive']
    normal={x['trace']['target']for x in baseline}
    must(len(normal)==1 and all(not r['trace']['writes']for r in baseline),'reference priority')
    level=next(iter(normal))
    values={z for x in baseline for z in x['trace']['observed']}
    eligible=sum(x['trace']['eligible']>0 and x['trace']['ready_intervals']>=1 for x in rows)
    # Only a higher in-engine integration budget while maps are not present; no system priority changes.
    modes=['normal']if values and max(values)<level else ['high']if values=={level}else []
    if armed:modes=[intervention]
    summary=dict(eligible_runs=eligible,eligible_treatments=modes,advance=False,observed_priorities=sorted(values),
                 within=[],coverage=all(x['trace']['exact_observations']==x['measure']['inputs']==x['measure']['callbacks']for x in rows))
    if not armed:return summary
    must(len(rows)==8 and len(baseline)==4,'paired design')
    for i in range(0,len(rows),2):
        a,b=rows[i:i+2]
        if a['arm']!='passive':a,b=b,a
        must(a['arm']=='passive'and b['arm']==intervention,'comparison')
        ta,tb=a['trace'],b['trace']
        same=(a['measure']['inputs']==b['measure']['inputs']and
            a['prefix']['room_numbers']==b['prefix']['room_numbers']and
            ta['ready_intervals']==tb['ready_intervals']>0 and
            not any(q['right_censored']for t in (ta,tb)for q in t['loads']))
        summary['within'].append(dict(reference=a['label'],candidate=b['label'],comparable_scope=same,
            applied=tb['writes']>0,active_ratio=b['measure']['active']/a['measure']['active'],
            missing_ratio=tb['unavailable_s']/ta['unavailable_s']if ta['unavailable_s']>0 else None,
            p99_ratio=tb['gap_p99_us']/ta['gap_p99_us'],peak_ratio=b['measure']['peak']/a['measure']['peak'],
            delta_missing_frames=tb['missing_frames']-ta['missing_frames']))
    if all(v['comparable_scope']and v['applied']and v['missing_ratio']and v['missing_ratio']>0 for v in summary['within']):
        values={k:geometric_mean(x[k]for x in summary['within'])for k in ('missing_ratio','active_ratio','p99_ratio','peak_ratio')}
        summary.update(ratios=values,advance=values['missing_ratio']<.95 and values['active_ratio']<1 and
            values['p99_ratio']<1.1 and values['peak_ratio']<1.05)
    return summary

def review(name,result):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    p=e/'work'/(slug(name)+'.json');s=read(p);book=p.parent/(name+'-receipts')
    must(sha(p)==read(book/'protocol.json')['protocol']and s['code']==stamp_files()and s['methods']==checked_sources(),'protocol')
    tag=next(iter(s['versions']));sig=s['versions'][tag]
    must(sha(d/'builds'/tag/'bin/SkulGym.dll')==sig and sha(e/'基准/design02.json')==s['design'],'binary')
    rows=[];views=[]
    for i,cmd in enumerate(s['jobs']):
        k=cmd[0];h=e/'实验'/k;b=s['blocks'][i//4];ref=Trace(e/'实验'/b['source']/'slot01')
        act=ref.recording/'actions.bin';r=book/(k+'.json');rec=read(r)
        must(not rec['exit']and len(rec['hashes'])==4 and all(sha(h/a)==x for a,x in rec['hashes'].items()),'receipt')
        meta=read(h/'manifest.json');settings=meta['options']['extra'];arm=s['roles'][k]
        must(meta['case']==ref.spec['case']and sha(act)==b['sha']and settings==json.loads(cmd[cmd.index('--extra')+1])and
          settings['LAB_LOAD_TEST']==arm and settings['LAB_PRESENT_PATH']=='original','case and identity')
        m,raw=inspect_one(h,act,sig,1,b['frames']);t=raw[0]
        must(len(raw)==1 and not m['alarms']and not m['page_growth']and m['finished'],'exposure')
        trace=extract(t,arm);u=at_prefix(t,t.num);concordance=compare(ref,t,t.num)
        must(not concordance['mask']['count'] and not u['sensors_used'],'preloaded actions')
        rows.append(dict(label=k,arm=arm,prefix=u,trace=trace,measure=m,donor=concordance,receipt=sha(r)))
        views.append(t)
        print(k,arm,trace['observed'],'events',len(trace['reset_events']),'updates',trace['reset_updates'],
          'missing',trace['missing_frames'],round(trace['unavailable_s'],4),'priority windows',trace['writes'])
    pairs=[]
    for i,j in combinations(range(len(rows)),2):
        u,v=rows[i],rows[j]
        marks=lambda t:[(q['kind'],q['state'])for q in t['trace']['reset_events']if q['kind'] in (1,2,3,7)]
        a,b=marks(u),marks(v)
        pairs.append(dict(i=i,j=j,same_setting=u['arm']==v['arm'],first_seed_event_difference=first_difference(a,b),
                    core=projection(views[i],views[j]),observed=compare(views[i],views[j],min(views[i].num,views[j].num))))
    result0=summarize(rows,s)
    save(e/'核验'/(slug(result)+'.json'),dict(**result0,intervention=s['intervention'],rows=rows,pairs=pairs,program=sig,
        protocol=sha(p),analysis=sha(Path(__file__)),reader=sha(here/'scene_trace.py'),
        scope='The time a map is unavailable is not the time to beat a game. Changes in play or native outcomes prevent equivalence. A large reduction can only justify further mechanism checks.'))
    print(result0)
if __name__=='__main__':review(*sys.argv[1:3])
