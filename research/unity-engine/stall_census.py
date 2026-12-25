"""Count long planning intervals and their coincident signals in existing sessions."""
from engine_run import *
from collections import Counter
from time_review import Trace
from decision_pass import strict_int
import gzip,numpy as np

def summary(t):
    root=t.recording;f=root/'ledger.bin.gz';m=read(root/'planmeta.json')
    with gzip.open(f,'rb')as z:c=np.frombuffer(z.read(),'<f4').reshape(-1,m['width'])
    names=m['columns'].split()
    def col(k):return strict_int(c[:,names.index(k)])
    must(len(c)==t.num and np.array_equal(col('frame'),t('tick'))and np.array_equal(col('sent'),t('proposed')),'ledger')
    matches=col('live')
    used=sum(col(k)for k in ['nRisk','nForecast','nGuard','nImpact','nTransit'])
    gc=np.r_[np.diff(t('gc0')),0];other=t('core')
    bins={}
    for v in (10,50,100,250,500,1000):
        mask=other>v*1000.
        bins[str(v)]=dict(n=int(mask.sum()),time_s=float(1.e-6*other[mask].sum()),
            no_network=int(np.sum(mask&(used==0))),with_gc=int(np.sum(mask&(gc>0))),gc_count=int(gc[mask].sum()),
            with_ten_objects=int(np.sum(mask&(t('objects')>=10))),combat=int(np.sum(mask&((matches&2)!=0))),
            at_end=int(mask[-1]))
    k=int(np.argmax(other))
    return dict(ledger=sha(f),meter=sha(t.slot/'meter-000.f64'),frames=t.num,wall=t.end['wall'],core_s=float(other.sum()*1e-6),bins=bins,
        worst=dict(index=k,ms=float(other[k]/1000),net=int(used[k]),gc=int(gc[k])if k+1<t.num else None,objects=int(t('objects')[k]),room=int(t('room')[k])))
def summarise(rows):
    c=Counter();bins={}
    for x in rows:
        c.update({k:x[k]for k in ('frames','wall','core_s')})
        for th,z in x['bins'].items():bins.setdefault(th,Counter()).update(z)
    return dict(overall=c,bins=bins,median_worst_ms=statistics.median(x['worst']['ms']for x in rows),max_ms=max(x['worst']['ms']for x in rows))
def examine(src,dest):
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/slug(src)/'rotations.json';v=read(p)
    records=[]
    for g in v['series']:
        for x in g['clock_health']['rows']:
            t=Trace(e/'实验'/slug(g['label'])/('slot%02d'%x['slot']),x['index'])
            s=summary(t)
            must(s['meter']==x['readback']and s['ledger']==x['journal']and s['frames']==x['actual'],'sealed evidence')
            records.append(dict(s,label=g['label'],slot=x['slot'],width=g['clients']))
    result={'all':summarise(records)}
    for width in {r['width']for r in records}:result[str(width)]=summarise([r for r in records if r['width']==width])
    save(e/'核验'/(slug(dest)+'.json'),dict(source=sha(p),observer=sha(Path(__file__)),panels=result,episodes=records,
         scope='Thresholds in milliseconds. Each higher threshold is a subset. Per-client wall sums overlap. The change in GC count covers the interval preceding the next control, which is missing at the final control. No network event and a simultaneous collection do not establish attribution.'))
    print('CLOSED',result['all']['overall'],result['all']['bins']['100'],result['all']['bins']['500'])
if __name__=='__main__':examine(*sys.argv[1:3])
