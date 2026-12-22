"""Offline extraction of finite trial manifests. A control tick is not by definition a physics callback."""
from evidence import *
import os,time
from collections import defaultdict
def export(runs,folder):
    rows=[];detail={}
    folder.mkdir(parents=True,exist_ok=True)
    for root in runs:
        spec=read(root/'manifest.json');slot=spec['options']
        q=result(root);rs=q['resource'];m=q['content'];a=m[0]
        docs={k:sha(root/k)for k in ('manifest.json','preflight.json','timing.json','safety.json','resources.jsonl')}
        detail[root.name]=dict(hashes=docs,metrics=q)
        for j,unit in enumerate(m):
            z=dict(id=q['label'],case=q['case'],mode=q['mode'],build=q['build'],k=q['slots'],episode=j%slot['repeats'],lane=1+j//slot['repeats'],batch=slot['batch'],
                frames=unit['frames'],end=unit['end'],startup=unit['startup'],reset=unit['reset'],seconds=unit['elapsed'],
                active_fps=unit['rate'],nominal_x=unit['x60'],cpu10k=unit['cpu_10k'],wall_us=unit['wall_us'],
                group_fps=q['rate'],cold_fps=q['cold_rate'],group_seconds=q['wall'],
                group_peak_mib=rs['sum_private_peak_observed'],group_cpu_measured=rs['CPU_observed'],
                peak_private=rs['peak_private'].get(str(1+j//slot['repeats'])),gpu_used_peak_global=rs['gpu_peak'],
                page_start=rs['page_start'],page_end=rs['page_end'],min_commit=rs['minimum']['available'],min_ram=rs['minimum']['free'],min_c=rs['minimum']['system_disk'],
                message_mean_ms=unit['reply_ms']['mean'],message_p99_ms=unit['reply_ms']['p99'],messages=unit['steps'])
            if unit.get('timing'):
                c=unit['checks']
                z.update(workers=unit['layout']['workers'],ack_errors=c['held_errors'],unread=c['unread'],bind_errors=c['bind_errors'],
                   unity_gaps=c['gaps'],sensor_errors=c['sensor_errors'],fixed_updates=c['fixed_steps'],game_time_errors=c['game_time_errors'],
                   simulated_time_ratio=unit['timing']['sim_time_ratio'],predicted_key_diff=c['proposed_diff'])
                for field in ('total','observe','decide','record','agentTotal','outside','between','interval','unscaled'):
                    if unit['timing'][field]:
                        for stat in ('mean','median','p95','p99','maximum'):z[field+'_'+stat]=unit['timing'][field][stat]
                if 'gc'in unit:
                    z.update(unit['gc'])
                    for field,v in unit['slices'].items():z[field+'_us']=v['mean']
            z.update({'end_'+k:unit['terminal'][k]for k in ('hp','damage','taken','kills','room','chapter','gold')})
            rows.append(z)
    headers=list(dict.fromkeys(k for r in rows for k in r))
    with (folder/'workloads.csv').open('x',encoding='utf-8-sig',newline='')as file:
        out=csv.DictWriter(file,fieldnames=headers);out.writeheader();out.writerows(rows)
    save(folder/'results.json',detail)
    print('PASS',folder.name,len(runs),len(rows),sum(v['frames']for v in rows),'ticks',flush=True)
    return rows

if __name__=='__main__':
    home=Path(os.environ['SKUL_EVIDENCE'])
    root=home/'实验';src=[]
    for key in sys.argv[2:]:
        if (home/'work'/(key+'.json')).exists():
            reg=read(home/'work'/(key+'.json'))
            src.extend(root/row[0]for row in reg['jobs'])
        else:src.append(root/key)
    must(len(src)==len(set(src))>0,'unique suite inputs')
    export(src,home/'核验'/sys.argv[1])
