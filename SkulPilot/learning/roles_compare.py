"""Cross-check matched windows at a fixed, available initial state.
Only one team's current observations can be used as features. Future observations are labels.
Unobserved actions still cannot be inferred causally from this diagnostic.
"""
from role_fit import *
def anchors(rows,lookahead=2600):
    for aa,bb in paired(rows):
        for a,b in ((aa,bb),(bb,aa)):
            # Pair a sustained interval with a later sustained or opening interval.
            # The observed combat context must remain comparable across both.
            for turn in (False,True):
                left=[q for q in a if not q['opening']]
                right=[q for q in b if q['opening']==turn]
                if not left or not right:continue
                matches=[]
                for j,r in enumerate(left):
                    for k,t in enumerate(right):
                        elapsed=t['frame']-r['frame']
                        if not 96<=elapsed<=lookahead or r['major']!=t['major'] or abs(r['gap']-t['gap'])>1.35:continue
                        if abs(r['crowd']-t['crowd'])>1 or abs(r['life']-t['life'])>.31:continue
                        if abs(math.log((r['maxFoe']+300)/(t['maxFoe']+300)))>1.2:continue
                        score=elapsed/1600+abs(r['gap']-t['gap'])*.75+abs(r['crowd']-t['crowd'])+abs(r['life']-t['life'])
                        matches.append((score,j,k))
                chosen=set();found=set()
                for score,j,k in sorted(matches):
                    if j in chosen or k in found:continue
                    chosen.add(j);found.add(k)
                    yield turn,left[j],right[k],score
def challenges(rows,examples):
    base={str(h):i for i,h in enumerate(examples.labels)}
    diff=[];out=[];ids=[];turns=[];flags=[];headers=[];frames=[];time=[];scope=[]
    for turn,q,later,quality in anchors(rows):
        # Remap the candidate to the same pressure, geometry, hp and equipped items.
        alt=dict(q,tier=q['other'],h=q['o'],a=q['b'],opening=turn)
        a=encode(q);b=encode(alt);y=np.array(encode(later)[3])-a[3]
        z=np.zeros(examples.x.shape[1])
        for row,data,sign in ((q,a,-1),(alt,b,1)):
            i=examples.offset+base[row['a']]*examples.d
            z[i:i+examples.d]+=sign*np.array(data[2])
            z[:examples.offset]+=sign*np.array(data[0]+data[1])
        diff.append(z);out.append(y);ids.append(q['seed']);turns.append(turn);flags.append(q['major'])
        headers.append(q['a']+'|'+q['b']);time.append(later['frame']-q['frame'])
        frames.append((q['name'],q['frame'],later['frame']));scope.append((q['room'],q['chapter'],q['tier'],q['other']))
    return np.array(diff),np.array(out),np.array(ids),np.array(turns),np.array(flags),np.array(headers),frames,scope
def judge(p,data,mode='fold'):
    x,y,switches,turns,kind,team,_,_=data
    score=np.zeros((len(y),3))
    ids={label:i for i,label in enumerate(p.labels)}
    if mode=='fold':sets=switches
    else:sets=np.array([tuple(sorted(a.split('|')))for a in team]);sets=np.array([str(list(k))for k in sets])
    for withheld in sorted(set(sets)):
        held=sets==withheld
        if held.sum()<12:continue
        train=~np.isin(p.seeds,np.unique(switches[held]))
        if mode!='fold':
            a,b=team[np.flatnonzero(held)[0]].split('|')
            keys=(ids[a],ids[b])
            train&=~np.isin(p.heads,keys).all(axis=1)
        if np.unique(p.seeds[train]).size<8:continue
        coeffs,_=p.solve(train)
        for k,b in enumerate(coeffs):
            score[held,k]=(x[held,:len(b)]@b)@p.u
    return score,y@p.u
def report(est,y,data,subset):
    _,_,seeds,turns,major,teams,_,_=data
    ok=subset&np.any(est!=0,axis=1)
    e=est[ok];a=y[ok];groups,idx=np.unique(seeds[ok],return_inverse=True)
    if len(groups)<2:return None
    idx=idx.reshape(-1)
    w=1/np.bincount(idx)[idx];w/=w.sum()
    mse=(a[:,None]-e)**2
    improvement=np.bincount(idx,weights=w*(mse[:,1]-mse[:,2]))*len(groups)
    agrees=(a[:,None]*e)>0
    choose=np.abs(a)>.14
    clear=(np.abs(e[:,2])>.18)&choose
    strong=np.abs(e[:,2])>.18
    mean=lambda x:np.average(x,weights=w,axis=0)
    decisive=float(mean(agrees[:,2]&clear)/max(1e-8,mean(clear)))
    acc=(mean(agrees*choose[:,None])/max(1e-8,mean(choose))).tolist()
    boost=np.random.default_rng(2167).choice(improvement,(3000,len(groups))).mean(axis=1)
    return dict(n=len(e),groups=len(groups),mse=mean(mse).tolist(),coverage=float(mean(strong)),direction=acc,decisive=decisive,
                calibrated=int(clear.sum()),tally=int(choose.sum()),effect=float(mean(np.sign(e[:,2])*a)),gain95=np.quantile(boost,[.025,.5,.975]).tolist())
def run(source,output):
    rows=dataset(source);p=Pairs(rows);data=challenges(rows,p)
    print('observational matches',len(data[0]),flush=True)
    _,_,seeds,turns,major,teams,frame,scope=data
    cfgs={}
    for partition in ['fold','pair']:
        z,y=judge(p,data,partition)
        stats={}
        for label,use in [('sustained',~turns),('sustainedMajor',~turns&(major>=2)),('sustainedMobs',~turns&(major<2)),('enter',turns),('enterMajor',turns&(major>=2)),('enterMobs',turns&(major<2))]:
            m=report(z,y,data,use)
            if not m:continue
            stats[label]=m
            print(partition,label,m['n'],m['groups'],np.round(m['mse'],4),np.round(m['gain95'],4),np.round(m['direction'],3),m['calibrated'],round(m['decisive'],3),flush=True)
        cfgs[partition]=stats
    output.write_text(json.dumps(dict(windows=len(data[0]),observational=True,source=source.name,results=cfgs),allow_nan=False,indent=1),encoding='utf8')
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
