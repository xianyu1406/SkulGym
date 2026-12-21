"""Diagnostics for fully crossed paired comparisons. Standard library only.
Rows must be independent training draws. Columns are the shared evaluation units.
Report method-of-moments components as estimated, including negative values.
The exact conditional variance of the *resampling distribution* need not
equal the population variance of the estimator.
"""
from math import sqrt,fsum,isfinite,isclose
from statistics import variance,mean,pvariance
from itertools import product
def estimate(table):
    x=[list(v)for v in table];r=len(x);c=len(x[0])if r else 0
    if r<2 or c<2 or any(len(row)!=c or not all(type(q)in (int,float)and isfinite(q)for q in row)for row in x):
        raise ValueError('complete, finite R by C observations required, with R,C >= 2')
    training=[mean(row)for row in x];episodes=[mean(q)for q in zip(*x,strict=True)]
    total=mean(training)
    sr=variance(training);sc=variance(episodes)
    rss=fsum((x[i][j]-training[i]-episodes[j]+total)**2 for i in range(r)for j in range(c))
    re=rss/((r-1)*(c-1))
    # Independent random row and column effects, plus an unreplicated residual.
    var=dict(training=sr-re/c,evaluation=sc-re/r,residual=re)
    mom=sr/r+sc/c-re/(r*c)
    # Conditional variance over multinomial row and column counts.
    conditional_r=(r-1)*sr/(r*r);conditional_c=(c-1)*sc/(c*c)
    crossed=conditional_r+conditional_c+rss/(r*r*c*c)
    if not isclose(mom,var['training']/r+var['evaluation']/c+re/(r*c),rel_tol=1e-10,abs_tol=1e-19):
        raise ArithmeticError('variance decomposition')
    return dict(rows=r,cols=c,mean=total,components=var,moment_variance=mom,
        row_only_variance=conditional_r,column_only_variance=conditional_c,
        product_bootstrap_variance=crossed,interaction_resampling=rss/(r*r*c*c),
        deleted_row_means=[(r*total-v)/(r-1)for v in training],deleted_column_means=[(c*total-v)/(c-1)for v in episodes])
def scenario(stats,rows,cols):
    """Sensitivity only. Planning projections truncate negative variance components."""
    if any(type(k)is not int or k<2 for k in (rows,cols)):raise ValueError('design')
    v=stats['components']
    parts=dict(training=max(v['training'],0)/rows,evaluation=max(v['evaluation'],0)/cols,residual=v['residual']/(rows*cols))
    return dict(rows=rows,cols=cols,nonnegative=all(y>=0 for y in v.values()),projected_se=sqrt(sum(parts.values())),variance=parts)
def plan(stats):
    r=stats['rows'];c=stats['cols']
    result=[scenario(stats,*params)for params in [(r,c),(2*r,c),(r,2*c),(2*r,2*c)]]
    s=result[0]['projected_se']
    return [dict(p,reduction=1-p['projected_se']/s if s else None)for p in result]
def test():
    # Brute-force all ordered multinomial draws; includes ties, negatives and interactions.
    for matrix in ([[0,1],[2,1]],[[2,0,6],[1,8,2]],[[1,2],[3,-2],[-1,4]],
                   [[1,1],[1,1]],[[1,-1],[-1,1]],[[0,0],[1,1]],[[0,1],[0,1]]):
        s=estimate(matrix)
        r,c=s['rows'],s['cols']
        for keep_r,keep_c,label in [(False,False,'product_bootstrap_variance'),(True,False,'column_only_variance'),(False,True,'row_only_variance')]:
            rr=product(range(r),repeat=r)if not keep_r else [range(r)]
            cc=list(product(range(c),repeat=c))if not keep_c else [range(c)]
            values=[mean(matrix[i][j]for i in a for j in b)for a in rr for b in cc]
            assert isclose(pvariance(values),s[label],rel_tol=1e-10,abs_tol=1e-13)
    noisy=estimate([[1,-1],[-1,1]])
    assert noisy['components']['training']<0 and noisy['components']['evaluation']<0 and noisy['moment_variance']<0
    assert not scenario(noisy,2,2)['nonnegative']
    for elem in ([], [[1,2]],[[1],[2]],[[1,0],[2]],[[1,2],[3,None]],[[0,1],[1,float('inf')]]):
        try:estimate(elem)
        except ValueError:continue
        raise AssertionError('accepted invalid matrix')
    print('PASS exhaustive resampling on seven matrices, negative moment estimates, missing units and variance algebra')
if __name__=='__main__':test()
