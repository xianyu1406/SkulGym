"""Retrospective fixed-horizon audit with episode-aware uncertainty. Does not train a policy."""
from horizon_masks import *
from statistics import mean,median
import sys,json,csv,hashlib,random,math,io
from pathlib import Path
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def preparation(x,cfg,q):
    a={h:sparse(x['f'],x['room'],x['harm'],x['eligible'],cfg['stride'],h,cfg['threshold'])for h in cfg['horizons']}
    keep=a[21]>=0
    require((~keep|(a[9]>=0)).all()and ((a[9]<0)|(a[3]>=0)).all(),'window nesting')
    ans={'case':q['case'],'unit':q['unit'],'section':q['section'],'kept':q['kept'],'kept_positive':q['positive'],'eligible':int(x['eligible'].sum())}
    for h,y in a.items():
        use=(y>=0);added=use&~keep;pos=y>0
        ans[str(h)]=dict(n=int(use.sum()),positive=int(pos.sum()),legacy=int(keep.sum()),legacy_positive=int((keep&pos).sum()),
                       added=int(added.sum()),added_positive=int((added&pos).sum()))
    require(ans['kept']<=int(keep.sum()),'unexpected training rows')
    return ans,a
def detailed(x,q,cfg,legacy):
    ans,masks=preparation(x,cfg,q);t=x['f'];h=cfg['focus'];s=masks[h]
    legacy_mask=masks[21]>=0;known=t[legacy_mask]
    require(np.array_equal(known,x['kept_origin'])and np.array_equal(s[legacy_mask],x['kept_label']),'frozen sample or label changed')
    f=x['forecast'];n=len(f);clock=np.arange(n);avail=(f>=0)&x['live']&x['exposed']
    sampled=np.zeros(n,bool);sampled[t]=x['eligible']
    require(np.array_equal(sampled,avail&(clock%cfg['stride']==0)),'sampling cadence')
    y=dense(clock,x['world'],x['taken'],x['live'],x['terminal'],avail,h,cfg['threshold'])
    def extend(values):
        target=np.full(n,-1,dtype='i1');target[t]=values;return target
    strict=extend(np.where(legacy_mask,s,-1));short=extend(s)
    probs=f.copy();probs[known]=x['kept_score']
    course={'common':metrics(f,strict,sampled),'specific':metrics(f,short,sampled),'dense_sampled':metrics(f,y,sampled),'dense_all':metrics(f,y,avail)}
    baseline=metrics(probs,strict,sampled)
    require(baseline['positive']==q['positive']and baseline['n']==q['kept'],'legacy validation window')
    # Positive support is restricted to a directly observable contiguous path.
    crit=(strict==1);shortpos=(short==1);recent=y==1
    origin=[('common',crit),('shorter',shortpos),('observed_positive',recent&sampled),('different_stride',recent&avail)]
    categories=attribution(clock,x['world'],x['taken'],x['live'],x['terminal'],origin,h,cfg['threshold'])
    cross=Counter()
    for frame,kind,lag,value,ending in categories['events']:
        if kind=='boundary':continue
        window=[]
        for j in range(frame-1,max(-1,frame-h-1),-1):
            if not x['live'][j]or x['world'][j]!=x['world'][frame]or x['taken'][j+1]<x['taken'][j]:break
            window.append(j)
        require(window,'nonempty')
        has=bool(np.any(f[window]>=0));ex=bool(np.any(avail[window]))
        if kind=='absent':
            cross['scored_but_protected'if has and not ex else'unpredicted'if not has else'other']+=1
            if not has and ending:cross['terminal_unpredicted']+=1
        if has:cross['has_score']+=1
        if ex:cross['exposed_score']+=1
        if np.any(x['sensed'][window]>0):cross['physical_cue']+=1
        if np.any(x['command'][window]):cross['issued_defense']+=1
        if np.any(x['can_defend'][window]&avail[window]):cross['ready_forecast']+=1
    def mismatches(z):
        return dict(disagrees=int(((z>=0)&(y>=0)&(z!=y)).sum()),dense_not_visible=int(((z>=0)&(y<0)).sum()))
    add=(short>=0)&(strict<0)
    extra=(short<0)&sampled&(y>=0)
    info=dict(case=q['case'],status=q['outcome'],course=course,original=baseline,
       common_check=mismatches(strict),specific_check=mismatches(short),new_short=metrics(f,short,add),
       dense_extra=metrics(f,y,extra),cross=dict(cross),events=categories,reconstruction=ans,
       reset_ticks=int((np.diff(x['taken'])<0).sum()),last_tick=n-1)
    return info
def pack(results):
    def summed(rows):
        h=[str(z)for z in (3,9,21)]
        return {key:dict(sum((Counter(row[key])for row in rows),Counter()))for key in h}
    train=results['training'];valid=results['validation']
    groups=Counter(row['status']for row in valid)
    summary=dict(training=dict(cases=len(train),seeds=len({q['unit']for q in train}),pre=summed(train),
            kept=sum(r['kept']for r in train),positive=sum(r['kept_positive']for r in train)),validation={})
    for section in ['all','death','limit']:
        v=[item for item in valid if section=='all'or item['status']==section]
        if not v:continue
        block=dict(cases=len(v),pre=summed([q['reconstruction']for q in v]),types={},contrasts={},slices={})
        sum_of=lambda f:sum(f(z)for z in v)
        for part in ('common','specific','dense_sampled','dense_all','new_short','dense_extra'):
            subset=[q[part]if part in ('new_short','dense_extra')else q['course'][part]for q in v]
            vv={k:sum(z[k]for z in subset)for k in ('origins','n','positive','unknown')}
            for metric in ('rate','nll','brier','mean_p'):
                values=[z[metric]for z in subset if z[metric]is not None]
                vv[metric]=mean(values)if values else None
            vv['contributing']=sum(x['n']>0 for x in subset)
            vv['pooled']=vv['positive']/vv['n']if vv['n']else None
            vv['bounds']=[vv['positive']/vv['origins'],(vv['positive']+vv['unknown'])/vv['origins']]if vv['origins']else None
            block['slices'][part]=vv
        for what in ('specific','dense_sampled','dense_all'):
            for metric in ('nll','brier','rate'):
                deltas=[q['course'][what][metric]-q['course']['common'][metric]for q in v if q['course']['common'][metric]is not None and q['course'][what][metric]is not None]
                rng=random.Random(851704)
                if not deltas:continue
                sample=sorted(sum(rng.choices(deltas,k=len(deltas)))/len(deltas)for i in range(10000))
                block['contrasts'][what+'_'+metric]=dict(n=len(deltas),diff=mean(deltas),increased=sum(x>0 for x in deltas),
                        interval=[sample[249],sample[9749]]if len(deltas)>1 and min(deltas)!=max(deltas)else None)
        block['events']={k:sum_of(lambda x:x['events'][k]) for k in ('n','amount','terminal_events','decreases')}
        for k in v[0]['events']['categories']:
            block['types'][k]={m:sum_of(lambda x:x['events']['categories'][k][m])for m in ['events','gross','ending']}
        for k in ('common_check','specific_check','cross'):
            block[k]=dict(sum((Counter(q[k])for q in v),Counter()))
        for k in ('common','shorter','observed_positive','different_stride','absent','boundary'):
            visible=[float(q['events']['categories'][k]['events']/q['events']['n'])for q in v if q['events']['n']]
            block['types'][k]['mean_event_fraction']=mean(visible)if visible else None
        summary['validation'][section]=block
    return summary
def analyze(d):
    cfg=read(d/'censor_protocol.json');src=read(d/'observations.json');base=read(d/'summary.json')
    require(sha(d/'censor_protocol.json')==src['protocol'],'registration')
    rows={'training':[],'validation':[]}
    for q in src['rows']:
        item=d/'inputs'/(q['case']+'.npz')
        require(item.resolve().is_relative_to(d)and sha(item)==q['identity'],'identity')
        with np.load(item,allow_pickle=False)as f:x={k:f[k]for k in f.files}
        part=q['section']
        if part=='training':
            rows[part].append(preparation(x,cfg,q)[0])
        else:rows[part].append(detailed(x,q,cfg,base))
    result=pack(rows);val=result['validation']['all'];train=result['training']
    require(val['cases']==24==len(set(q['case']for q in rows['validation']))and train['cases']==41 and train['seeds']==14,'conditions')
    require(train['kept']==718828 and train['positive']==19007,'historical fit')
    require(val['slices']['common']['n']==base['windows']==114135 and val['slices']['common']['positive']==base['positives']==1835,'frozen targets')
    value=mean(r['original']['nll']for r in rows['validation'])
    require(math.isclose(value,base['curves']['all']['original']['nll'],rel_tol=1e-10,abs_tol=1e-10),'macro reconstruction')
    return result,rows
def save(d,name,obj):
    f=d/name
    if not f.exists():f.write_text(json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=1,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    require(obj==read(f),'changed '+name)
def main(d):
    tests();result,rows=analyze(d);save(d,'统计.json',result);save(d,'验证事件.json',rows)
    print('PASS',result['training']['pre']['9'],flush=True)
    y=result['validation']['all']
    print(y['events'],y['common_check'],y['specific_check'],flush=True)
    print('PASS',[(k,y['slices'][k]['n'],y['slices'][k]['positive'])for k in y['slices']])
if __name__=='__main__':main(Path(__file__).resolve().parent)
