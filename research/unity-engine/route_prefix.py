"""Compare a fixed-input replay to the corresponding recorded prefix, never the later victory.
The source includes a live controller. Absolute rates between modes are deliberately excluded.
"""
from fixed_castle import *

def compare(a,b,n):
    def delta(keys):
        flags=np.zeros(n,dtype=bool)
        for k in keys:
            flags|=a(k)[:n]!=b(k)[:n]
        changes=np.flatnonzero(flags)
        return dict(count=len(changes),first=int(changes[0])if len(changes)else None)
    groups={'mask':['mask'],'held':['held','sampled'],'button_edge':['pressed','released'],
       'enabled':['inputEnabled'],'clear':['inputClear'],'repeat':['inputRepeat'],'double':['inputDouble'],
       'room':['roomNext'],'position':['px','py'],'hp':['hp','hpmax'],'combat':['kills','damage','bosses','taken'],
       'inventory':['bone','gold'],'timing':['delta','fixedDt','globalDt','speed'],
       'unity_random':['randomA','randomB','randomC','randomD']}
    result={k:delta(v)for k,v in groups.items()}
    for key,fields in [('room_first',['room']),('pose_and_progress',['px','py','hp','hpmax','roomNext','damage','taken','kills','bosses','bone','gold'])]:
        result[key]=delta(fields)
    return result

def at_prefix(t,n):
    must(0<n<=t.num and np.all(np.diff(t('unity')[:n])==1),'continuous frame coverage')
    result={k:float(t(k)[n-1])for k in ('roomNext','hp','hpmax','damage','kills','taken','gold','bone','bosses')}
    edges=np.flatnonzero(np.diff(t('roomNext')[:n]))+1
    return dict(end=result,n=n,entry=sha(t.folder/'entry.json'),meter=sha(t.slot/'meter-000.f64'),
      sensors_used=int(np.count_nonzero(t('observe')[:n])),
      room_changes=edges.tolist(),room_numbers=[int(t('roomNext')[j])for j in [0,*edges]],
      input_sha=hashlib.sha256(t('mask')[:n].astype('<i4').tobytes()).hexdigest(),
      fixed=int(np.sum(t('fixedNext')[:n]-t('fixed')[:n])),
      initial_rng=hashlib.sha256(np.array([t(k)[0] for k in ('randomA','randomB','randomC','randomD')],dtype='<f8').tobytes()).hexdigest())

def run(source,out):
    e=envroot('SKUL_EVIDENCE');f=e/'核验'/(slug(source)+'.json');q=read(f)
    must(len(q['groups'])==1 and len(q['rows'])==4 and q['analysis']==sha(here/'fixed_castle.py'),'review identity')
    base=q['groups'][0]['source']
    ref=Trace(e/'实验'/base/'slot01');rows=[];data=[]
    for r in q['rows']:
        t=Trace(e/'实验'/r['name']/'slot01');n=t.num
        must(t.spec['case']==ref.spec['case'] and n==r['measure']['inputs']==r['measure']['callbacks'] and
          r['measure']['lanes'][0]['meter']==sha(t.slot/'meter-000.f64') and n<=ref.num,'replay identity')
        v=at_prefix(t,n);a=at_prefix(ref,n)
        must(v['input_sha']==a['input_sha']and not v['sensors_used'],'delivered masks')
        d=compare(ref,t,n)
        rows.append(dict(name=r['name'],live_prefix=a,replay=v,comparison=d))
        data.append(t)
        print(r['name'],n,'rooms',a['end']['roomNext'],v['end']['roomNext'],
              'first changes',*[d[k]['first']for k in ('mask','held','button_edge','unity_random','position','timing','room','combat')])
    pairs=[dict(left=i,right=j,diff=compare(a,b,min(a.num,b.num)))
           for (i,a),(j,b) in combinations(enumerate(data),2)]
    save(e/'核验'/(slug(out)+'.json'),dict(source=sha(f),method=sha(Path(__file__)),rows=rows,pairs=pairs,
         scope='Fixed inputs are verified. Fields depending on the disabled sensor path (including hasMap) are unobserved. Compare at equal frame counts only. A mismatch need not be caused by presentation. The donor victory is never an endpoint in this comparison.'))
if __name__=='__main__':run(*sys.argv[1:3])
