"""Leave-seed-out comparison of the actual gear priors and a name-independent predictor.
No live changes, labels only from already audited, natural development trajectories."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['MKL_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
from pathlib import Path
import sys,json,math,collections,subprocess,hashlib,numpy as np,gzip
from loadout import dataset,context,feature,signals,GRADE
import pricing_fit
from collections import Counter
def features(rows,actual,stats,manual):
    common=[];general=[];named=[];codes=[];outcomes=[];seed=[];support=[]
    for r,z in zip(rows,actual,strict=True):
        env=[r['cap'],r['at_revive'],z['share'],r['physical_scale'],r['magic_scale']]
        legacy=0;attrs=Counter();count=0;gear=Counter();grades=Counter()
        for j,item in enumerate(r['inventory']):
            if not item:continue
            name,a,b,grade=item.split('|')
            gear['item/'+name]+=1;grades[grade]+=1
            available=stats.get(name,Counter())
            raw,x=pricing_fit.features(r['chapter'],r['gear_count'],env,available)
            legacy+=z['prior'][j];count+=1
            general_phys=available[2]*(1-z['share']);general_magic=available[3]*z['share']
            attrs['attack']+=general_phys+general_magic
            attrs['life']+=available[0]/max(80,r['cap'])
            attrs['guard']+=math.log(max(.25,available.get(4,1)))
            attrs['cooldown']+=available[22]
            attrs['agility']+=available[27]+available[28]
            attrs['crit']+=available[9]+.4*available[10]
            attrs['stat']+=raw
        feat=feature(r)
        common.append({k:v for k,v in feat.items() if not k.startswith(('item/','quality','effect/','pair/','affinity/','active'))})
        signals_={k:v for k,v in feat.items() if k.startswith(('effect/','pair/','affinity/','active'))}
        for slot in r['inventory']:
            if not slot:continue
            name,one,two,_=slot.split('|')
            for a in (one,two):signals_['provided/'+a]=signals_.get('provided/'+a,0)+.55
        general.append([count/9,sum(z['grade'])/120,grades['Legendary']*.4,grades['Unique']*.4,z['keywords']/200,
            attrs['attack'],attrs['life'],attrs['guard']*4,attrs['cooldown'],attrs['agility']*.6,attrs['crit']*2,attrs['stat']/100])
        named.append([legacy/100]);codes.append((signals_,gear));seed.append(r['seed'])
        out,hp=signals(r)
        outcomes.append([out,hp,.53*out+1.42*hp-.44*r['life_lost']-.72*(r['end']=='death')])
        support.append([int(r['kind']!='normal'),int(r['chapter']>=3),int(r['gear_count']>=9)])
    def encode(records):
        ks=sorted({k for r in records for k in r});return np.array([[r.get(k,0)for k in ks]for r in records]),ks
    head,headnames=encode(common);glyphs,glyphnames=encode([x[0]for x in codes]);gear,names=encode([x[1]for x in codes])
    base=np.asarray([context(q)for q in rows])
    return [base,head,np.asarray(general),glyphs,np.asarray(named),gear],np.array(outcomes),np.array(seed),np.asarray(support),[[],headnames,[],glyphnames,[],names]
def folds(blocks,y,seeds):
    unique,counts=np.unique(seeds,return_counts=True)
    case=np.searchsorted(unique,seeds)
    variants={'base':[0,1],'stat':[0,1,2],'structural':[0,1,2,3],'manual':[0,1,2,3,4],
        'observed':[0,1,2,3,5],'combined':[0,1,2,3,4,5]}
    scores={};estimates={}
    for name,cols in variants.items():
        predictions=np.zeros_like(y);coefficients=[]
        sizes=[np.full(b.shape[1],k) for b,k in zip(blocks,[.7,22,2.8,32,2.8,32])]
        sizes[0][0]=.001
        x=np.column_stack([blocks[k]for k in cols])
        indices=np.cumsum([0]+[b.shape[1] for b in blocks])
        lam=np.concatenate([sizes[k]for k in cols])
        active=np.concatenate([np.full(blocks[k].shape[1],k in (1,3,5)) for k in cols])
        occur=np.sum(np.array([np.any(x[seeds==g]!=0,axis=0)for g in unique]),axis=0)
        for n,q in enumerate(unique):
            hold=seeds==q;train=~hold
            groups=occur-np.any(x[hold]!=0,axis=0)
            enough=(~active)|((groups>=2)&(np.count_nonzero(x[train],axis=0)>=5))
            penalty=(lam*(1+active*2/np.maximum(1,groups)))[enough]
            xx=x[train][:,enough];yy=y[train]
            w=1/np.sqrt(counts[case[train]]);w=w/w.mean()
            for _ in range(3):
                coef=np.linalg.solve(xx.T@(xx*w[:,None])+np.diag(penalty),xx.T@(yy*w[:,None]))
                res=yy-xx@coef
                w=1/np.sqrt(counts[case[train]])/np.sqrt(1+(res[:,0]/.92)**2+(res[:,1]/.6)**2);w/=w.mean()
            predictions[hold]=x[hold][:,enough]@coef
            if 4 in cols:
                j=sum(blocks[a].shape[1] for a in cols[:cols.index(4)])
                coefficients.append(coef[np.count_nonzero(enough[:j])].tolist())
        scores[name]=predictions
        if coefficients:estimates[name]=np.quantile(coefficients,[.05,.5,.95],axis=0).tolist()
        print('fitted',name,x.shape,flush=True)
    return scores,estimates
def train(samples):
    rows=[s['room'] for s in samples]
    output=[s['legacy'] for s in samples]
    attr={}
    for s in samples:
        for key,features_ in s['attrs'].items():
            values=Counter({int(i):v for i,v in features_.items()})
            if key in attr:assert attr[key]==values
            else:attr[key]=values
    blocks,y,seeds,context_data,names=features(rows,output,attr,True)
    forecast,coeff=folds(blocks,y,seeds)
    summary={}
    for segment,mask in [('all',np.ones(len(seeds),bool)),('major',context_data[:,0]==1),('late',context_data[:,1]==1),('full_bag',context_data[:,2]==1)]:
        unique=sorted(set(seeds[mask]))
        scores={}
        for name,p in forecast.items():
            mse=np.asarray([np.mean((y[(seeds==g)&mask]-p[(seeds==g)&mask])**2,axis=0)for g in unique])
            scores[name]=mse
        contrasts={}
        for a,b in [('base','structural'),('stat','structural'),('structural','manual'),('structural','observed'),('observed','combined')]:
            gain=scores[a][:,-1]-scores[b][:,-1]
            spread=np.random.default_rng(7013).choice(gain,(5000,len(gain))).mean(axis=1)
            contrasts[a+'_to_'+b]=[int(sum(gain>0)),np.quantile(spread,[.025,.5,.975]).tolist()]
        means={n:v.mean(axis=0).tolist()for n,v in scores.items()}
        print(segment,len(unique),int(mask.sum()),{k:round(q[-1],5)for k,q in means.items()})
        print('manual difference',contrasts['observed_to_combined'],flush=True)
        summary[segment]=dict(seeds=len(unique),n=int(mask.sum()),mse=means,contrasts=contrasts)
    out=dict(seeds=sorted(map(int,set(seeds))),number=len(rows),source={r['name']:r['trace'] for r in rows},manual_coefficients=coeff,comparisons=summary)
    return out
