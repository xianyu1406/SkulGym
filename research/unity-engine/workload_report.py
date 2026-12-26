"""Build a standalone Chinese report from checked, de-identified measurements only."""
from pathlib import Path
import sys,json,hashlib,html,math
from native_capacity_export import reconstruct
from capacity_choice import choose
from balanced_runs import rebuild
from residual_followup import score
from scene_costs import compare
from era_contrast import compute

HERE=Path(__file__).resolve().parent
def check(ok,why):
    if not ok:raise ValueError(why)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def load(source):
    inputs={}
    def read(key):
        f=source/(key+'.json');inputs[f.name]=sha(f)
        return json.loads(f.read_bytes())
    def capacity(key,case,depth):
        x=read(key)
        check(x['schema']=='native-capacity/1'and x['stats']==reconstruct(x['batches']),'host identity')
        check(all(v['load']['scene']==case and v['load']['cold_depth']==depth and v['load']['workers']==1 for v in x['batches']),'scope')
        return [dict(s,depth=depth,qualified=True)for s in x['stats'].values()if s['batches']>=2]
    hero=capacity('hero-capacity26','hero',1)
    base=capacity('native-width-eight26','tree',1)
    overlap=capacity('native-width-stagger26','tree',2)
    triple=capacity('native-width-express26','tree',3)
    repeat=capacity('hero-replication26','hero',1)
    nine=capacity('native-width-upper26','tree',1)
    cohorts=[]
    for key,rows in (('hero',hero),('tree',base+overlap+triple)):
        panels={}
        for goal in ('throughput','cold'):
            entries=[]
            for limit in range(1,9):
                result=choose(rows,goal,limit)
                pick=result['choice']
                chart=[]
                for width in range(1,limit+1):
                    subset=[r for r in rows if r['width']==width]
                    row=choose(subset,goal,width)['choice']
                    if pick['width']==width:row=pick
                    chart.append(row)
                entries.append(dict(limit=limit,rows=chart,selected=pick,best=result['best_observed']))
            panels[goal]=entries
        cohorts.append(dict(name=key,panels=panels))
    phase=read('phase-outcome26');check(score(phase)==phase['result'],'phase outcome')
    scene=read('scene-costs26');check(compare(scene['studies'])==scene['summary'],'loading intervals')
    gc=read('balanced-engine_gc26');local=read('balanced-engine_l3_26')
    for z in (gc,local):check(rebuild(z)==z['result'],'group results')
    trial=read('engine-era-26');q=compute(trial['samples'])
    check(trial['schema']=='engine-era/1' and q==trial['result'] and all(x['comparable']for x in q['scenes'].values()),'equal work is required')
    check(len(hero)==len(base)==8 and len(repeat)==len(nine)==3,'width ranges')
    check(set(z['width'] for z in repeat)=={6,7,8}and set(z['width']for z in nine)=={7,8,9},'replication')
    return dict(cohorts=cohorts,era=q,phase=phase['result'],loads=scene['summary'],
        memory=gc['result'],local=local['result'],repeat=repeat,nine=nine),inputs

def pct(value):return ('+'if value>1 else '')+format(100*(value-1),'.1f')+'%'
def render(data):
    panels=json.dumps(data['cohorts'],ensure_ascii=True,separators=(',',':'),allow_nan=False)
    check('<'not in panels and '>'not in panels,'raw strings')
    phase=data['phase'];m=data['memory'];a=data['local']
    total=data['era'];numbers=[]
    for c,name in [('tree','树人'),('hero','勇者')]:
        u=total['scenes'][c]
        fs=u['geometric_means'];x=u['contrasts']['combined']
        numbers.append('<tr><th>'+name+'</th>'+''.join(f'<td>{fs[str(i)]["hz"]:,.0f}</td>'for i in range(4))+
                      '<td class="accent">'+pct(x['hz']['ratio'])+'</td><td>'+pct(x['inclusive_hz']['ratio'])+'</td></tr>')
    differences=[]
    for c,name in [('tree','树人'),('hero','勇者')]:
        d=total['scenes'][c]['contrasts']
        val=total['scenes'][c]['jobs_by_environment']['hz']['ratio']
        changes=[pct(d[item]['hz']['ratio'])for item in ('earlier_jobs','current_jobs','fixed_default','fixed_one')]
        differences.append('<tr><th>'+name+'</th>'+''.join('<td>'+z+'</td>'for z in changes)+f'<td>{val:.3f}</td></tr>')
    replicated=[]
    for title,group in [('树人',data['nine']),('勇者',data['repeat'])]:
        replicated.append('<tr><th>'+title+'</th>'+''.join('<td>'+next((f'{r["active_hz"]:,.0f}'for r in group if r['width']==n),'—')+'</td>'for n in (6,7,8,9))+'</tr>')
    values={'DATA':panels,'ERA':''.join(numbers),'WORKERS':str(total['default_workers']),
            'CLIENTS':str(total['clients']),'INPUTS':format(total['frames'],','),'FACTORS':''.join(differences),
            'REPEAT':''.join(replicated),'HIT':str(phase['hits']),'TARGET':str(phase['target_count']),
            'SAME':str(phase['pairs']['center']['equal']),'DONE':str(phase['pairs']['center']['equal_completed']),
            'FAILED':str(phase['pairs']['center']['equal_died']),'NATIVE':format(phase['predicted'],','),
            'MEM':pct(m['effects']['peak'][0]['mean_ratio']),'TAIL':pct(m['effects']['p99'][0]['mean_ratio']),
            'HERTZ':pct(m['effects']['hz'][0]['mean_ratio']),'CPU':pct(a['effects']['hz'][0]['mean_ratio']),
            'LOAD1':pct(data['loads']['studies'][1]['effects']['missing_ratio']),
            'LOAD2':pct(data['loads']['studies'][2]['effects']['missing_ratio'])}
    page=(HERE/'workload_page.in').read_text(encoding='utf8')
    for k,v in values.items():
        check('@@'+k+'@@'in page,'unbound '+k)
        page=page.replace('@@'+k+'@@',v)
    check('@@'not in page and 'https:'not in page and '<iframe'not in page and 'fetch('not in page,'offline report')
    return page

def write(dest):
    source=HERE/'matched-results';d,x=load(source)
    page=render(d);receipt=dest.with_suffix('.sources.json')
    check(not dest.exists() and not receipt.exists(),'new destination')
    with dest.open('x',encoding='utf8',newline='\n')as h:h.write(page)
    with receipt.open('x',encoding='utf8',newline='\n')as h:
        json.dump(dict(report=sha(dest),sources=x,template=sha(HERE/'workload_page.in'),code=sha(Path(__file__))),h,indent=1,sort_keys=True)
    print('VERIFIED',len(x),sha(dest))
if __name__=='__main__':write(Path(sys.argv[1]))
