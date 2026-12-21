"""Matched training ablation of sample identities versus optimization order.
NumPy only. This module is game-independent. A filter is a Boolean eligibility
mask decided by the caller. Four schedules preserve the same sample count.

A = original pool in the original order, C = changed contents in original slots
P = original pool with the new order,   F = filtered pool in its own order.
A and F reproduce the naive comparison. The control schedules are linked by
a deterministic bijection. Common records are moved in exactly the same way.
"""
import numpy as np
import hashlib
def check(x,text):
    if not x:raise ValueError(text)
def digest(arr):
    return hashlib.sha256(np.ascontiguousarray(arr,dtype='<i8').tobytes()).hexdigest()
def propose(eligible,size,seed):
    eligible=np.asarray(eligible)
    check(eligible.dtype==np.bool_ and eligible.ndim==1,'boolean vector required')
    check(isinstance(size,int)and not isinstance(size,bool)and 0<size<=int(eligible.sum()),'invalid sample size')
    scores=np.random.default_rng(seed).random(len(eligible))
    # Include an explicit tie check. Only the order statistic at the boundary matters.
    def draw(ids):
        values=scores[ids];rank=np.argpartition(values,size-1)
        if size<len(values):check(values[rank[size-1]]<values[rank[size:]].min(),'tied cutoff')
        return np.sort(ids[rank[:size]])
    return draw(np.arange(len(scores),dtype=np.int64)),draw(np.flatnonzero(eligible))
def linked(before,after):
    a,f=np.asarray(before),np.asarray(after)
    check(a.dtype.kind in 'iu' and f.dtype.kind in 'iu' and a.ndim==1 and a.shape==f.shape and len(a)>0,'equal-length integer vectors')
    check(a.min()>=0 and f.min()>=0 and max(int(a.max()),int(f.max()))<2**63,'row ids outside range')
    a=a.astype('i8',copy=False);f=f.astype('i8',copy=False)
    check(len(np.unique(a))==len(a)and len(np.unique(f))==len(a),'unique record identities')
    _,common_left,common_right=np.intersect1d(a,f,assume_unique=True,return_indices=True)
    only_left=np.ones(len(a),bool);only_left[common_left]=False
    only_right=np.ones(len(f),bool);only_right[common_right]=False
    # Pair unmatched records in their own source order. Never inspect outcomes, labels or model scores.
    permutation=np.empty_like(f)
    permutation[common_right]=common_left
    permutation[only_right]=np.flatnonzero(only_left)
    p=a[permutation]
    c=a.copy();c[only_left]=f[only_right]
    check(np.array_equal(c[permutation],f) and np.array_equal(np.sort(permutation),np.arange(len(a))),'mapping')
    check(np.array_equal(c[~only_left],a[~only_left])and np.array_equal(f[~only_right],p[~only_right]),'bad shared row placement')
    return dict(A=a,C=c,P=p,F=f),permutation
def schedule(eligible,size,seed):
    eligible=np.asarray(eligible)
    a,f=propose(eligible,size,seed)
    rows,perm=linked(a,f)
    n_removed=int((~eligible[a]).sum())
    check(n_removed==int((rows['C']!=rows['A']).sum()),'membership change did not match filter')
    note=dict(removed=n_removed,moved=int((perm!=np.arange(len(a))).sum()),n=len(a),seed=seed,
              hashes={k:digest(v)for k,v in rows.items()},permutation=digest(perm))
    return rows,note
def effects(f):
    # Accept scalars or paired arrays. Negative values favor the treatment for losses.
    a,c,p,g=[f[k]for k in 'ACPF']
    return dict(total=g-a,contents=((c-a)+(g-p))/2,order=((p-a)+(g-c))/2,
                interaction=(g-p)-(c-a),fixed=c-a,resorted=g-p,placebo=p-a,clean_order=g-c)
if __name__=='__main__':
    for size in (1,3,24,60):
        for seed in range(8):
            ok=np.ones(90,bool);ok[::3]=False
            plans,note=schedule(ok,size,seed)
            assert all(len(r)==len(np.unique(r))==size for r in plans.values())
            assert np.all(ok[plans['F']]) and np.all(ok[plans['C']])
            assert set(plans['A'])==set(plans['P']) and set(plans['F'])==set(plans['C'])
            assert note['moved']==sum(plans['A']!=plans['P'])==sum(plans['F']!=plans['C'])
            e=effects({k:v.astype('f8')for k,v in plans.items()})
            assert np.allclose(e['contents']+e['order'],e['total'])
    for before,after in [([1,2,3],[3,1,2]),([4,3],[2,1]),([3],[3]),([40,20,2],[2,20,5])]:
        r,m=linked(before,after);assert np.all(r['C'][m]==r['F'])
    def failure(func,*args):
        try:func(*args)
        except ValueError:return
        raise AssertionError('accepted invalid input')
    for a,f in [([1,1],[1,2]),([1],[1,2]),([-1],[2]),([1.2],[2]),([1,2],[1,1])]:failure(linked,a,f)
    failure(propose,np.ones(10),2,0);failure(propose,np.ones(10,bool),11,0)
    clean=np.ones(8,bool);s,n=schedule(clean,8,3)
    assert n['moved']==n['removed']==0 and all(np.array_equal(s[k],s['F'])for k in 'ACP')
    print('PASS linked sample schedules, placement, invalid inputs and effect identities')
