"""Wall time vs control count for read-only spans of complete observed episodes."""
from collections import Counter,defaultdict
import statistics
from pathlib import Path
import sys
import numpy as np

from engine_run import envroot,must,read,save,sha,slug
from actor_review import load_actor

def intervals(mask):
    changes=np.diff(np.r_[False,mask,False].astype('i1'))
    return list(zip(np.flatnonzero(changes==1).tolist(),np.flatnonzero(changes==-1).tolist()))

def groups(rows,match_scene=True):
    pool=defaultdict(list)
    for row in rows:
        counters=Counter()
        for span in row['pauses']:
            label=(row['case'],span['room'],span['map'] if match_scene else '')
            key=(*label,counters[label]);counters[label]+=1
            pool[key].append((row['label'],row['slot'],span))
    matched=[];skipped=Counter()
    for key,pairs in pool.items():
        must(len({(a,b)for a,b,s in pairs})==len(pairs),'same process')
        if len(pairs)<3:reason='coverage'
        elif any(s['left']or s['right']for _,_,s in pairs):reason='edge'
        elif min(s['steps']for _,_,s in pairs)<20:reason='short'
        else:reason=None
        if reason:
            skipped[reason]+=1
            skipped[reason+'_segments']+=len(pairs)
            continue
        item=dict(key=list(key),segments=len(pairs))
        for field in ('steps','seconds'):
            values=[s[field]for _,_,s in pairs]
            must(min(values)>0,'complete')
            item[field]=statistics.stdev(values)/statistics.mean(values)
        matched.append(item)
    return dict(matched=matched,skipped=dict(skipped),count=len(pool),
      median={name:statistics.median(t[name]for t in matched) if matched else None for name in ('steps','seconds')},
      clock_lower=sum(t['seconds']<t['steps']for t in matched),equal=sum(t['seconds']==t['steps']for t in matched))

def examine(m,hz,labels):
    n=len(m['before'])
    times=np.r_[m['before'],m['end'][-1]]/hz
    must(np.all(np.diff(times)>0)and times[0]==0,'durations')
    def item(i,j):
        return dict(begin=i,stop=j,steps=j-i,seconds=float(times[j]-times[i]),left=i==0,right=j==n,
           map=labels[int(m['map'][i])],room=int(m['room'][i]),cross=bool(np.any(m['roomAfter'][i:j]!=m['room'][i])),
           pressed=int(np.count_nonzero(m['pressed'][i:j])),fixed=int(m['fixedAfter'][j-1]-m['fixed'][i]))
    keys=m['held'].astype('i4');why=m['why']
    pauses=[item(i,j)for i,j in intervals(m['globalDt']==0)]
    holds=np.isin(why,[k for k,l in labels.items()if l.startswith('hold release ')])
    sequences=[]
    for i,j in intervals(holds):
        indices=np.arange(i,j)
        masks=np.array([int(labels[int(why[z])].split()[2])for z in indices],dtype='i4')
        actual=np.flatnonzero((keys[i:j]&masks)==masks);first=i+int(actual[0])if len(actual)else None
        prompt=i>0 and labels[int(why[i-1])]=='read release prompt'
        retry=j<n and labels[int(why[j])]=='recheck release'
        sequences.append(dict(item(i,j),prompt=prompt,retry=retry,first=first,active=len(actual),
            delay=float(times[first]-times[i-1]) if prompt and first is not None else None,
            retry_time=float(times[j]-times[i-1]) if prompt and retry else None))
    checks=Counter(labels[int(q)]for q in why if labels[int(q)] in ('read release prompt','recheck release'))
    return dict(n=n,seconds=float(times[-1]),pauses=pauses,holds=sequences,checks=dict(checks))

def run(name,tags):
    e=envroot('SKUL_EVIDENCE');dst=e/'核验'/(slug(name)+'_pauses.json')
    refs={};rows=[]
    must(len(tags)==len(set(tags)) and tags,'unique')
    for label in tags:
        path=e/'核验'/(slug(label)+'_rooms.json');q=read(path)
        must(q['qualified'] and q['summary']['all_confirmed'],'reference')
        refs[label]=sha(path)
        for r in q['lanes']:
            folder=e/'实验'/(label+'_clients')/('slot%02d'%r['slot'])
            must(sha(folder/'actor.f64')==r['meter'],'inputs')
            a,h,w,table=load_actor(folder)
            must(len(a['tick'])==r['n']and np.array_equal(a['held'],a['requested']),'length')
            item=examine(a,h,table)
            rows.append(dict(item,label=label,slot=r['slot'],case=q['case'],
                labels=sha(folder/'actor.labels'),columns=sha(folder/'actor.columns')))
    tab={}
    for c in sorted(set(r['case']for r in rows)):
        subset=[r for r in rows if r['case']==c]
        tab[c]=dict(scene=groups(subset),ordinal=groups(subset,False))
        for a,b in tab[c].items():print(c,a,len(b['matched']),b['clock_lower'],b['median'],b['skipped'])
    record=dict(code=sha(Path(__file__)),refs=refs,signals=rows,groups=tab,
         scope='Engineering starts. Common labels cannot establish a common trajectory. A bound key is not proof of a task completed. Timestamp is sampled at control start, not at the service call.')
    if dst.exists():must(read(dst)==record,'repeat')
    else:save(dst,record)
if __name__=='__main__':run(sys.argv[1],sys.argv[2:])
