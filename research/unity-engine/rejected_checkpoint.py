"""Keep an interrupted native handoff visible without turning it into accepted progress."""
from pathlib import Path
import json,sys,hashlib,math
def require(ok,reason):
    if not ok:raise ValueError(reason)
KEYS=('availableFlags','activeFlags','highestMirror','mirrorWins','defeats','rescued','clues','hiddenLevel','emperor','normalEnding','witch','gear')
def compute(x):
    require(x['schema']=='rejected-handoff/v1'and x['not_promoted']is True,'not accepted')
    a,t,h,c=(x[k]for k in ('before','terminal','home','fresh'))
    require(all(set(v)==set(KEYS)for v in (a,t,h,c)),'field coverage')
    require([k for k in KEYS if h[k]!=c[k]]==['availableFlags']and h['availableFlags']!=c['availableFlags'],'unresolved field')
    require(x['fields']==['availableFlags','tech']and x['event']['target']=='secret'and not x['event']['confirmed'],'objective')
    require(x['result']=='death'and x['health']==0 and not x['event']['dark']and not x['event']['emperor']and
        x['event']['dark_frame']<0 and x['event']['emperor_frame']<0,'terminal')
    require(t['mirrorWins']==c['mirrorWins']>a['mirrorWins']and t['highestMirror']==c['highestMirror']>=x['level'],'story counter')
    require(0<=x['held_disagreements']<=x['sampled']and x['sampled']+x['unobserved']<x['frames'],'sample coverage')
    require(len(x['guards'])==3 and all(all(math.isfinite(g[k])and g[k]>0 for k in ('cpu','elapsed','peak'))for g in x['guards']),'resource accounting')
    changes=x['timeline']
    require(all(0<=v['tick']<x['frames']for v in changes)and all(i['tick']<j['tick']for i,j in zip(changes,changes[1:])),'timing')
    require(changes[-1]['state'][0]==t['clues']and changes[-1]['state'][5]==t['mirrorWins']and
         not any(w['state'][1]or w['state'][2]for w in changes),'route')
    return dict(status='rejected',controls=x['frames'],attempts=1,clients=len(x['guards']),
            story_added=c['mirrorWins']-a['mirrorWins'],defeats_added=c['defeats']-a['defeats'],
            missing=x['observed_missing'],unmet=x['observed_gaps'],clues=t['clues'].bit_count(),
            opened=c['gear']-a['gear'],from_count=a['gear'],to_count=c['gear'],
            available_home=h['availableFlags'],available_cold=c['availableFlags'],
            active=h['activeFlags'],peak=max(g['peak']for g in x['guards']),
            cpu=sum(g['cpu']for g in x['guards']),monitored=sum(g['elapsed']for g in x['guards']))
def extract(p):
    r=json.loads(p.read_bytes())
    keep=('result','frames','level','health','event','observed_gaps','observed_missing','not_promoted','fields',
         'timeline','sampled','unobserved','held_disagreements')
    x=dict(schema='rejected-handoff/v1',evidence=hashlib.sha256(p.read_bytes()).hexdigest(),
        **{k:r[k]for k in keep},**{k:{u:r[k][u]for u in KEYS}for k in ('before','terminal','home','fresh')},
        guards=[{k:g[k]for k in ('samples','elapsed','cpu','peak','minima')}for g in r['guards']],
        scope='Real terminal death in a requested extended encounter. The game main-story counter increased. Native home and fresh-read technology availability differed. No automatic promotion or credit for the hidden bosses. This measurement remains outside the accepted campaign ledger.')
    x['summary']=compute(x)
    return x
def verify(x):
    q=compute(x);require(q==x['summary'],'mismatch');return q
if __name__=='__main__':print(verify(json.loads(Path(sys.argv[1]).read_bytes())))
