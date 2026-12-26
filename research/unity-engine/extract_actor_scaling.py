"""Reconcile each native audit with the public portable denominators, once per receipt."""
from actor_groups import CASES,scripts,references,placement,links,slug,sha,save,read,envroot,must
from actor_group_audit import audit
from actor_scaling import compare_groups,evaluate,SCHEMA
import sys,math
def flatten(r):
    fields=('active','applied','case','cold','comparable','cpu','dispatch','forecast','frames','group_private',
            'inclusive','minima','overlap','peak','percentiles','rate','width')
    q={k:r[k]for k in fields}
    q.update(proof=r['receipt'],source_actors=True,lanes=[])
    must(r['applied']==placement(r['width'])and r['launch']['depth']==r['applied']['depth'],'deployment')
    for z in r['lanes']:
        p=z['projection']
        valid=z['comparable'] and p['common_prefix']==p['through']==z['n']==CASES[r['case']] and not p['core']['changes']and not any(z['controls'].values())
        q['lanes'].append(dict(verified=valid,frame_log=z['frames'],**{k:z[k]for k in ('actions','cpu','end','fixed','n','observed','samples_with_forecasts','slot','start','terminal')}))
    return q
def reduction(names,revalidate=True):
    e=envroot('SKUL_EVIDENCE')
    sources={};registry=references();rows=[];program=scripts()
    for tag in names:
        h=e/'核验'/(slug(tag)+'_players.json');x=read(h)
        d,e,p,s,r,g,book=links(tag,0)
        must(x['study']==sha(p) and x['approved']and x['sources']==registry and x['scripts']==program and s['previous']==sources,'lineage')
        sources[tag]=sha(h)
        must(x['maximum']==len(sources)+2 and (tag==names[-1]or x['next_width']),'width')
        if revalidate:
            actual=[audit(tag,i)for i in range(len(s['runs']))]
            if s.get('recovery'):
                from actor_recovery import certify
                actual=[certify(s,e),*actual]
            must(actual==x['groups'],'native repeat')
        rows.extend(map(flatten,x['groups']))
    y=compare_groups(rows)
    must(set(y['tables'])==set(CASES),'scenarios')
    for c,t in x['history'].items():
        for n,data in t.items():
            must(all(math.isclose(y['tables'][c][n][k],v,rel_tol=1e-10)for k,v in data.items()),'denominators')
    doc=dict(schema=SCHEMA,player=registry['player'],program=registry['program'],sources=list(sources.values()),
        groups=rows,summary=y,replicas=2,
        scope='Real closed-loop clients. A repeated trajectory is one workload, never an independent game, win or training update. The audited input, world and forecast projections cannot certify every Unity field. Per-group latency percentiles are averaged, not pooled. Per-process peak and sampled simultaneous memory maxima differ. Cold excludes a separate outer admission window. See dispatch for the wrapper after admission.')
    evaluate(doc)
    return doc
if __name__=='__main__':
    dest=envroot('SKUL_EVIDENCE')/'核验'/(slug(sys.argv[1])+'.json')
    out=reduction(sys.argv[2:])
    if dest.exists():must(read(dest)==out,'existing output')
    else:save(dest,out)
    print('AUDITED',out['summary']['clients'],out['summary']['frames'],sha(dest))
