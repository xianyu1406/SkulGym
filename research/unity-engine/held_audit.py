"""Independent post-registration check of commands, chronology, actual switches and cost."""
from engine_run import *
from time_review import Trace,tapetest,table,discontinuities
from contact_review import proof
from verify_queries import typed,pooled
from load_review import boot
from delivery_audit import account
from evidence import distribution,limits
import numpy as np

def measured(root,job,case,role,basis,source):
    label=job[0];path=root/'实验'/label
    p=path/'slot01'
    q=read(path/'manifest.json');b=read(path/'preflight.json');s=read(path/'safety.json')
    must(s['admissions']==1 and s['save_unchanged']and s['original_binaries_unchanged']and s['no_clients']and not s['faults'],'supervision')
    must(s['resources']==sha(path/'resources.jsonl')and b['extra_panel']==basis['register'],'run association')
    must(q['case']==source['case']and q['start']>basis['at']and q['driver']==basis['launcher'],'locked conditions')
    arm=basis['arms'][int(role[0]=='b')]
    must(q['options']['extra']==arm['settings']and read(p/'admission.json')['dll']==basis['binary'],'version or parameters')
    t=Trace(p);n=t.num
    must(t.layout['workers']==(31 if role[0]=='a'else 1)and t.layout['random']and t.layout['detail']and t.layout['body'],'meter')
    must(t.end['case']==case['case']and t.end['mode']=='full'and n<=case['frames'],'trajectory')
    seed=read(p/'e000/entry.json')
    must(seed['seed']==q['case']['request']['seed']and seed['difficulty']==q['case']['request']['difficulty']and seed['traits']==q['case']['request']['traits'],'setup')
    must(sha(p/'start.json')==case['start']and sha(p.parent.parent/case['source']/'slot01/actions.bin')==case['sha'],'recording')
    audit=account(p/'meter-000.f64')
    control=tapetest(t,root/'实验'/case['source']/'slot01/actions.bin')
    v=t.facts();r=limits(path/'resources.jsonl');marker=proof(p)
    switches=[k['total']for k in (typed(p,0),pooled(p,0))if k is not None]
    issue=[]
    if not audit['complete']or not marker['complete']or marker['frames']!=n:issue.append('actual input or callback')
    if control['game_time_errors']:issue.append('scaled timesteps')
    if r['page_end']!=r['page_start']:issue.append('pagefile')
    if any(v0['faults']for v0 in switches):issue.append('query')
    if 'guarded'in [arm['settings'].get(key) for key in ('LAB_QUERY','LAB_INDEX')]and not switches:issue.append('missing sentinels')
    intro=None
    if arm['settings'].get('LAB_BOOT')=='bounded':
        clock=boot(p);check={event['name']:event for event in clock['milestones']}
        intro=dict(prompt=check['prompt']['fixed'],ready=clock['fixed'],events=[v['name']for v in clock['milestones']],
                first=check['fixed-interval']['fixed'],release=check['reverted-at-limit']['fixed'])
        if intro['prompt']!=481 or intro['ready']!=511 or (intro['first'],intro['release'])!=(30,480):issue.append('title')
    requested=t.end['request_seconds'];active=t.end['wall'];intervals=np.diff(t('stamp'))*1e6/t.frequency
    startup=t.end['startup'];reset=t.end['reset'];after_idle=active-requested
    record=dict(label=label,role=role,scene=q['case']['type'],chapter=q['case']['request']['chapter'],
            level=seed['difficulty'],talent_sum=sum(seed['traits']),tech_bits=len(seed['tech']),input_budget=case['frames'],
            inputs=n,terminal=t.end['terminal'],callbacks=marker['callbacks'],sim_s=v['timing']['ingame_s'],rate=v['rate'],active_s=active,
            warm_start_s=startup,reset_s=reset,cpu_s=t.end['process_cpu'],cold_s=s['elapsed'],supervisor_s=t.end['host_cpu_total'],
            physical=v['checks']['fixed_steps'],startup_state=seed['map'],init_clock=int(t('unity')[0]),
            errors=issue,not_in_rpc_s=after_idle,peak_private=r['peak_private']['1'],footroom=r['minimum'],
            caller_visible={key:control[key]for key in ('gaps','held_errors','bind_errors','unread','sensor_errors','game_time_errors','proposed_diff')},
            sentinels=switches,title=intro,press=bytes_digest(p/'actions.bin'),native_overrides=discontinuities(t))
    return record,intervals

def bytes_digest(path):
    # No private content copied to this supplementary report.
    return sha(path)

def report(label,basis_name,name):
    root=envroot('SKUL_EVIDENCE');plan=read(root/'work'/(slug(label)+'.json'))
    selection=root/'基准'/(slug(basis_name)+'.selection.json')
    basis=read(selection)
    must(plan['conditions']==basis['arms']and plan['extra_design']==basis['register'] and plan['driver']==basis['launcher'],'comparison lock')
    must(plan['code']==basis['planner']and sha(here/'block_review.py')==basis['observer'],'frozen primary analysis')
    must(len(plan['blocks'])==24 and len(plan['jobs'])==96,'four per start')
    allrows=[];hist={'a':[],'b':[]}
    for i,case in enumerate(plan['blocks']):
        origin=read(root/'实验'/case['source']/'manifest.json')
        must(origin['start']>basis['at']and origin['options']['build']=='stock','untouched source')
        for j,role in enumerate(case['order']):
            row,dt=measured(root,plan['jobs'][4*i+j],case,role,basis,origin)
            allrows.append(row);hist[role[0]].append(dt)
    by={}
    for kind in hist:
        rows=[v for v in allrows if v['role'][0]==kind];q=lambda key:sum(r[key]for r in rows)
        must(len(rows)==48 and set(r['level']for r in rows)==set(range(-1,11))and {v['talent_sum']for v in rows}=={0,72},'condition coverage')
        by[kind]=dict(inputs=q('inputs'),available=q('input_budget'),physical=q('physical'),callbacks=q('callbacks'),active=q('active_s'),
           game_time=q('sim_s'),wall=q('cold_s'),cpu=q('cpu_s'),monitor_cpu=q('supervisor_s'),
           weighted_active=q('inputs')/q('active_s'),weighted_cold=q('inputs')/q('cold_s'),logic_rate=q('sim_s')/q('active_s'),
           cpu_10k=q('cpu_s')*10000/q('inputs'),pacing_us=distribution(np.concatenate(hist[kind])),
           private_max=max(r['peak_private']for r in rows),private_median=statistics.median(r['peak_private']for r in rows),
           startup_median=statistics.median(r['warm_start_s']for r in rows),reset_median=statistics.median(r['reset_s']for r in rows),
           endpoints=dict(Counter(r['terminal']for r in rows)),alerts=[r['label']for r in rows if r['errors']],
           active_post_dispatch=q('not_in_rpc_s'),control_failures=sum(sum(v for k,v in r['caller_visible'].items()if k!='proposed_diff')for r in rows))
        print(kind,by[kind])
    file=root/'核验'/(slug(name)+'.json')
    save(file,dict(summary=by,rows=allrows,configuration=sha(selection),program=sha(Path(__file__)),protocol=sha(root/'work'/(label+'.json'))))
    print('PASS independent accounting',len(allrows))
if __name__=='__main__':report(*sys.argv[1:4])
