"""Tie the held portion of the registered study to sealed outcomes without changing them."""
from custody import *
from collections import Counter

def reopened(label,cut):
    p=A/(label+'.json');plan=read(p);batch=A/label;stop=read(A/'phase-hold.json');out=read(batch/'exit.json')
    design=read(S/'design.json');prior=read(A/'baseline.json')
    must(sha(p)==out['identity'] and sha(batch/'exit.json')==stop['opening'] and out['profiles_unchanged'] and
         sha(S/'design.json')==plan['design']==prior['sha'] and sha(A/'baseline.json')==plan['baseline'],'design')
    must(stop['drain']==sha(A/'DRAIN')and stop['pause']==sha(S/'STOP')and
         all(sha(S/k)==sha(S/(k+'.pause03'))for k in ('STOP','STOP3','STOP4','STOP5')),'drain')
    for name,h in plan['previous'].items():
        t=name.split('-')[0];must(sha(W/'studies'/t/'receipts'/(name+'.json'))==h,'earlier outcome changed')
    must(out['entered']+out['left']==[v['position']for v in plan['jobs']],'allocation gap')
    must(sha(batch/'resources.jsonl')==out['trace'],'resource trace')
    watch=[json.loads(x)for x in (batch/'resources.jsonl').read_bytes().splitlines()if x]
    must(all(not t['alarms']for t in watch)and len({t['page_total']for t in watch})==1,'alarms')
    op=N/'work/分批复核'/cut/'receipt.json';log=read(op);d=N/'试验/05-整局对照'/cut
    must(all(sha(N/k)==h for k,h in log['files'].items()),'verified audit')
    index=read(d/'checks.json')
    must(all(sha(d/k)==v for k,v in index['members'].items())and index['active_study']==plan['design'],'checked studies')
    byname={v['name']:v for v in read(d/'units.json')};disputes={v['name']for v in read(d/'disputes.json')}
    items=[]
    for t in plan['jobs']:
        if t['position']not in out['entered']:continue
        tag=t['tag'];name=t['name'];item=byname[name]
        h=W/'studies'/tag;ref=h/'receipts'/(name+'.json');q=read(ref)
        f=batch/(name+'.closed.json');a=read(f);ct=[p0 for p0 in (h/'attempt_costs').glob(name+'-*.json')if sha(p0)==a['attempt']]
        must(len(ct)==1 and a['checked']and not a['issues']and a['receipt']==sha(ref)and
             q['verified']and q['inputs']==a['frames']==item['input_frames']and item['status']==q['status']==a['status']and
             a['safety']['save_unchanged']and a['safety']['removed']and a['safety']['game_exited']and
             q['policy']==design['program_sha']and q['registration']==t['registration']==sha(h/'registration.json') and
             q['probes']==q['matched']>0 and not item['read_bit_errors'],'new evidence')
        c=read(ct[0])
        items.append(dict(position=t['position'],outcome=q['status'],wrapper_s=c['wall'],engine_s=a['seconds'],
           terminal_chapter=q['chapter'],inputs=q['inputs'],matched=q['matched'],receipt=sha(ref),
           private_mib=c['private_peak_observed']/2**20,observed_cpu=c['cpu_observed'],closure=sha(f)))
    names={t['name']for t in plan['jobs']if t['position']in out['entered']}
    must(not(names&plan['previous'].keys())and set(byname)|disputes==names|set(plan['previous'])and not set(byname)&disputes,'outcome partition')
    cost=read(N/'成本'/cut/'成本.json')['phases']['deployment'];stats=read(d/'stats.json')
    must(cost['assigned_units']==len(byname)+len(disputes)and cost['closed']==len(byname)==stats['confirmed']==log['completed'],'counts')
    comparison=[]
    name=prior['paused'];tag=name.split('-')[0]
    previous=W/'studies'/tag/'paused'/(name+'-2')
    for folder in [previous/name,W/'runs'/name]:
        path0=folder/'progress.jsonl';target=read(previous/'attempt.json')['frame']
        rows=[json.loads(k)for k in path0.read_bytes().splitlines()]
        m=next(z for z in rows if z['frame']==target)
        times={};start=rows[0]['elapsed']
        for x in rows:
            if x['frame']<=target:times.setdefault(x['chapter'],x['elapsed']-start)
        comparison.append(dict(file=sha(path0),frame=m['frame'],seconds=m['elapsed']-start,room=m['room'],milestones=times))
    return dict(protocol=sha(p),exit=sha(batch/'exit.json'),cohort=sha(op),study=plan['design'],checked=sha(d/'checks.json'),
         n=len(byname),disputed=len(disputes),untouched=len(design['order'])-len(byname)-len(disputes),count=len(design['order']),
         covered_cells=stats['cell_counts'],complete_blocks=stats['all_complete'],pairs=stats['primary']['win']['n'],
         attempts=cost,runs=items,history=comparison,inputs=sum(a['inputs']for a in items),probes=sum(a['matched']for a in items),
         elapsed=out['elapsed'],minima={k:min(x[k]for x in watch)for k in ('free','available','system_disk','gpu_free')},
         telemetry=len(watch),peak_clients=max(len(t['active'])for t in watch),page_total=watch[0]['page_total'],
         total_peak_sampled=max(sum(v['private']for v in t['active'].values())for t in watch),
         checker=sha(Path(__file__)),scope='One control path may change game state and task duration. Never rank policies or infer acceleration from deaths.')
if __name__=='__main__':
    v=reopened('opening26','cut14');dst=A/'reconciled.json'
    if dst.exists():must(read(dst)==v,'changed reconstruction')
    else:save(dst,v)
    print('CLOSED',v['n'],v['disputed'],v['untouched'],v['inputs'],v['probes'],v['history'])
