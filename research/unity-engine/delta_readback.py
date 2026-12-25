"""Secondary mechanism analysis, linking raw timing reads to earliest visible divergence."""
from engine_run import *
from time_review import Trace
from collections import defaultdict
import numpy as np,statistics

def diff(x,y,key):
    n=min(x.num,y.num);a=x(key)[:n];b=y(key)[:n];at=np.flatnonzero(a!=b)
    return dict(first=int(at[0])if len(at)else None,different=len(at),largest=float(np.abs(a-b).max()))
def comparison(first,second,out):
    e=envroot('SKUL_EVIDENCE');runs={};pooled=defaultdict(list);identity={};links=[]
    for role,tag in [('simulated',first),('bridge',second)]:
        p=e/'核验'/(slug(tag)+'.json');q=read(p);links.append(sha(p))
        for name,items in q['measurements'].items():
            source=Trace(e/'实验'/slug(name)/'slot01')
            times=source('unscaled')
            ident=sha(source.recording/'actions.bin')
            if name in identity:must(identity[name]==ident,'shared source')
            identity[name]=ident
            for r in items:
                key=role+'/'+r['mode'];t=Trace(e/'实验'/r['name']/'slot01')
                must(t.spec['options']['tape']['sha']==ident and t.spec['case']==source.spec['case'],'role differs')
                now=diff(source,t,'globalDt')
                onset={k:float(t(k)[0])for k in ['px','py','vx','vy','delta','globalDt']}
                detail=dict(global_drift=now,first_frame=onset,recorded_unscaled_initial=float(times[0]),
                   reference_game_initial=float(source('globalDt')[0]),result=r,source=name,selection=key,
                   median_absolute_global_vs_recorded=float(np.median(abs(times[:t.num]-t('globalDt')))))
                runs[t.slot.parent.name]=detail;pooled[key].append(detail)
    summary={}
    for key,entries in pooled.items():
        must(len(entries)==16,'eight clock tapes with two independent processes')
        n=[z['result']for z in entries]
        a=dict(n=len(n),position_first_step_divergences=sum(r['position_prefix']==0 for r in n),
            global_first_step_divergences=sum(r['global_drift']['first']==0 for r in entries),
            room_presence=sum(r['room_arrival_agreement']for r in n),endpoint=sum(r['match_endpoint']for r in n),
            shorter=sum(r['missing']>0 for r in n),pressures_or_input=sum(r['unverified']for r in n),
            prefix_median=statistics.median(r['position_prefix']for r in n),
            prefix_mean=statistics.mean(r['position_prefix']for r in n),
            global_delta_diff=sum(r['global_drift']['different']for r in entries),
            fixed_disagreements=sum(r['physics_changed']for r in n),
            overlap=sum(r['common']for r in n),observed_ticks=sum(r['frame_count']for r in n),
            outside_reads=sum(r['exposure']['outside']for r in n),core_mean=statistics.mean(r['core_distance']for r in n))
        summary[key]=a;print(key,a)
    save(e/'核验'/(slug(out)+'.json'),dict(sources=links,code=sha(Path(__file__)),summary=summary,detail=runs,
          limits='The global clock intervention was planned after observing early divergence in the first experiment. Only the treatment order within each separate executable is balanced. No task-success inference or future input for a live policy.'))
if __name__=='__main__':comparison(*sys.argv[1:4])
