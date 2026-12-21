"""Recompute split integrity from opaque, role-specific identifiers.
No game, user paths, external libraries or real seed values are required.
A normalized starting inventory is not a save identity. A missing edge is
unknown, not evidence of independence. The graph has one parent per node.
"""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import json
def require(q,m):
    if not q:raise ValueError(m)
def token(x):
    return type(x)is str and x.strip()==x and len(x)>0
def index_rows(rows):
    table={}
    for r in rows:
        node=r['node']
        require(token(node)and node not in table,'duplicate node')
        require(r['parent']is None or token(r['parent']),'invalid parent')
        require(type(r['known_root'])is bool,'must declare root observability')
        require(not(r['parent']and r['known_root']),'child also declared root')
        for k in ('seed','profile','trace','input','output'):
            require(r[k]is None or token(r[k]),'token type')
        table[node]=r
    return table
def resolve(rows):
    table=index_rows(rows);parent={};chains={}
    for v,r in table.items():
        u=r['parent']
        if u is not None:
            require(u in table,'missing parent node')
            require(r['input'] is not None and r['input']==table[u]['output'],'broken save boundary')
        parent[v]=u
    for start in sorted(table):
        pending=[];seen=set();n=start
        while n is not None and n not in chains:
            require(n not in seen,'cycle')
            seen.add(n);pending.append(n);n=parent[n]
        body=chains.get(n,())
        while pending:
            u=pending.pop();body=body+(u,);chains[u]=body
    for k,r in table.items():
        r['root']=chains[k][0]if table[chains[k][0]]['known_root']else None
        r['depth']=len(chains[k])-1
    return table,chains
def coverage(nodes,table):
    known=lambda field:{table[i][field] for i in nodes if table[i][field]is not None}
    return dict(n=len(nodes),**{field:len(known(field))for field in ('seed','profile','trace','root')},
        root_unknown=sum(table[i]['root']is None for i in nodes),max_depth=max([table[i]['depth']for i in nodes]or[0]))
def compare(left,right,table,paths):
    # Count condition identities; the number of cross-products of runs can be misleading.
    a,b=set(left),set(right)
    require(len(a)==len(left)and len(b)==len(right)and a|b<=table.keys(),'duplicate or missing membership')
    result=dict(same_node=len(a&b))
    for field in ['seed','trace','profile','root']:
        def valid(group):return {table[i][field]for i in group if table[i][field]is not None}
        va=valid(a);vb=valid(b)
        missing=sum(table[i][field]is None for i in a|b)
        result[field]=dict(shared=len(va&vb),right_affected=sum(table[i][field]in va for i in b),
                left_affected=sum(table[i][field]in vb for i in a),unknown=missing,
                finding='overlap'if va&vb else 'unknown'if missing else'disjoint')
    result['right_inherits_left']=sum(bool(set(paths[n][:-1])&a)for n in b)
    result['left_inherits_right']=sum(bool(set(paths[n][:-1])&b)for n in a)
    result['shared_direct_parent']=len({table[n]['parent']for n in a if table[n]['parent']is not None}&
                                       {table[n]['parent']for n in b if table[n]['parent']is not None})
    return result
def evaluate(doc):
    rows=[dict(r)for r in doc['nodes']]
    table,paths=resolve(rows)
    report={}
    for family,splits in doc['partitions'].items():
        for key,group in splits.items():
            require(group and len(group)==len(set(group))and set(group)<=table.keys(),'membership')
        report[family]=dict(samples={k:coverage(z,table)for k,z in splits.items()},
           contrasts={a+'__'+b:compare(splits[a],splits[b],table,paths)for a,b in combinations(sorted(splits),2)})
    results=dict(partitions=report,checks={})
    for name,claim in doc.get('requirements',{}).items():
        group=doc['partitions'][claim['study']];a=group[claim['left']];b=group[claim['right']]
        q=compare(a,b,table,paths)
        fields=claim['disjoint']
        allowed={'seed','profile','root','trace'}
        require(bool(fields)and set(fields)<=allowed,'unknown field')
        bad=[field for field in fields if q[field]['finding']=='overlap']
        uncertain=[field for field in fields if q[field]['finding']=='unknown']
        status='overlap' if bad or q['same_node']else'unknown'if uncertain else'disjoint'
        results['checks'][name]=dict(status=status,overlap=bad,unknown=uncertain)
    return results
def tests():
    def base(k,**kw):
        r=dict(node=str(k),parent=None,known_root=True,input='input'+str(k),output='output'+str(k),
            trace='record'+str(k),seed='world'+str(k),profile='budget'+str(k))
        return dict(r,**kw)
    a=base(1);b=base(2,parent='1',known_root=False,input='output1')
    c=base(3,parent='1',known_root=False,input='output1')
    d=base(4,known_root=False);e=base(5,profile='budget1')
    v,w=resolve([dict(i)for i in (a,b,c,d,e)])
    q=compare(['2'],['3'],v,w)
    assert q['seed']['finding']=='disjoint' and q['root']['finding']=='overlap'and q['shared_direct_parent']==1
    assert compare(['1'],['3'],v,w)['right_inherits_left']==1
    assert compare(['1'],['4'],v,w)['root']['finding']=='unknown'
    q=compare(['1'],['5'],v,w);assert q['profile']['shared']==1 and q['root']['shared']==0
    v,w=resolve([a,dict(b,seed='world1',trace='record1')])
    assert compare(['1'],['2'],v,w)['trace']['shared']==compare(['1'],['2'],v,w)['seed']['shared']==1
    for bad in ([b],[a,a],[a,dict(b,input='broken')],[dict(a,parent='2',input='output2',known_root=False),b]):
        try:resolve([dict(r)for r in bad])
        except ValueError:continue
        raise AssertionError('bad lineage accepted')
    print('PASS lineage: cycles, missing/broken parents, duplicate, siblings, inherited and independent equal-value state')
def verify(d):
    load=lambda f:json.loads((d/f).read_bytes())
    d0=load('lineage.json');out=evaluate(d0)
    require(out==load('checks.json'),'report differs')
    require(all(row['status']=='disjoint'for row in out['checks'].values()),'overlap or unverified partition')
    print('PASS identity checks',len(out['checks']),'families',len(out['partitions']))
    return out
if __name__=='__main__':tests();verify(Path(__file__).resolve().parent)
