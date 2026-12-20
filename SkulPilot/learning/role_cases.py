from role_fit import *
import gzip
def make(data,weights,out,count=624):
    bank=json.loads(weights.read_bytes())
    beta=np.array(bank['coeff']).reshape(-1,3)
    shared=np.array(bank['opening']).reshape(-1,3)
    def target(row,initial):
        q=dict(row,opening=initial)
        base,ranks,features,y=encode(q)
        a=bank['heads'].index(q['a'])if q['a'] in bank['heads'] else None
        y=np.asarray(ranks)@beta[:bank['ranks']]
        if a is not None:
            n=bank['ranks']+a*bank['effects']
            y+=np.asarray(features)@beta[n:n+bank['effects']]
        y+=np.asarray(base)[[5,14,15,16]]@shared
        return y.tolist()
    rows=dataset(data)
    ids=np.random.default_rng(3102).choice(len(rows),count,replace=False)
    with out.open('w',encoding='utf8') as f:
        for k,i in enumerate(ids):
            q=rows[i].copy()
            if k%12==0:q.update(h='NoTrainingExample_4',a='notrainingexample')
            if k%19==0:q.update(o='OtherExample_3',b='otherexample')
            alt=dict(q,h=q['o'],tier=q['other'],a=q['b'])
            vals=[z for q2 in [target(q,False),target(alt,False),target(q,True),target(alt,True)]for z in q2]
            scene=dict(chapter=q['chapter'],count=q['crowd'],kind=q['major'],distance=q['gap'],armor=q['armor']/q['cap'],life=q['life'],scarcity=float((1.-q['life'])))
            print(json.dumps(dict(current=q['h'],next=q['o'],grade=q['tier'],alternate=q['other'],scene=scene,target=vals),separators=(',',':')),file=f)
if __name__=='__main__':make(*map(Path,sys.argv[1:4]))
