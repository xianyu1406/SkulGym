"""Block-adjusted timing. The six launch blocks are technical repeats of only two scenes."""
from fidelity import *
from summary_table import export
def main(e):
    reg=read(e/'work/thread_cost01.json')
    roots=[e/'实验'/v[0]for v in reg['jobs']]
    folder=e/'核验/jobs01'
    rows=export(roots,folder)
    assert len(rows)==30
    table={};comp={}
    for r in rows:
        idx=int(r['id'][4]);k=int(r['id'][-1])
        must(r['workers']==(k or 31) and r['frames']==7200 and r['mode']=='full'and not sum(r[v]for v in ('ack_errors','unread','bind_errors','unity_gaps','sensor_errors')),'invalid comparisons')
        table[idx,k]=r
    def compare(x,y,field):
        return seed_bootstrap([table[i,x][field]/table[i,y][field]for i in range(1,7)])
    for k in (0,1,2,4,8):
        batch=[table[i,k]for i in range(1,7)]
        comp[str(k)]=dict(levels={typ:statistics.median(r['active_fps']for r in batch if r['case']==typ)for typ in ('combat','tree')},
          median={v:statistics.median(q[v]for q in batch)for v in ('active_fps','wall_us','cpu10k','startup','peak_private','cold_fps','interval_p95','interval_p99','total_mean','observe_mean','decide_mean','record_mean','outside_mean','fixed_updates')},
          ratios={v:compare(k,0,v)for v in ('active_fps','cpu10k','cold_fps','interval_p95','interval_p99')})
        print('workers',k,{v:round(n,2)for v,n in comp[str(k)]['median'].items()if v in ('active_fps','cpu10k','cold_fps','interval_p95','interval_p99','peak_private')},'rate gain',comp[str(k)]['ratios']['active_fps']['mean'])
    save(folder/'paired_summary.json',comp)
    print('PASS two workloads in six order blocks')
if __name__=='__main__':main(Path(os.environ['SKUL_EVIDENCE']))
