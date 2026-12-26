"""Consume completed native goal audits. Never export paths, account data or saves."""
from campaign_ledger import check,tally,evaluate
import json,sys,hashlib
from pathlib import Path
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def make(root,work,tags):
    profile=sha(root/'profile.json');validator=sha(root/'audit_campaign.py')
    rows=[]
    for tag in tags:
        check(tag.isidentifier(),'input')
        p=root/(tag+'.review.json');v=read(p);q=root/(tag+'.plan.json');plan=read(q)
        check(v['version']==profile and v['protocol']==sha(q)and v['check']==validator and plan['mode']=='single','release')
        run=work/tag;report=read(run/'report.json')
        check(v['source']==sha(run/'report.json')and len(report['runs'])==len(v['attempts'])and v['goal']==plan['label'],'link')
        guards=[{k:x[k]for k in ('samples','peak','cpu','elapsed','minima')}for x in v['guards']]
        reduced=[]
        for i,(a,b)in enumerate(zip(v['attempts'],report['runs']),1):
            r=run/('play-%04d'%i);s=run/('reopen-%04d'%i)
            check(b['verified'] and a['source']==sha(r/'episode.json')and a['checkpoint']==sha(r/'native-slot/checkpoint.dat')
               ==sha(s/'native-slot/source.dat')and a['reopened']==sha(s/'observed.json'),'cold state')
            check(a['success']==b['assessment']['goal_met']and a['unmet']==b['assessment']['remaining'],'result')
            m={k:a[k]for k in ('ordinal','source','continued','planned','ending','level','terminal','controller_frames','health',
                    'bosses','wins_before','wins_after','tutorial_before','tutorial_after','rescue_before','rescue_after',
                    'witch_before','witch_after','gear_before','gear_after','success')}
            reduced.append(dict(m,cold_verified=True,game_result=a['win_source']in ('UI.GameResult.ShowEndingResult','UI.EndingGameResult.Show')))
        rows.append(dict(start=v['goal'],limit=plan['runs'],receipt=sha(p),attempts=reduced,guards=guards,met=v['met']))
    out=dict(schema='native-campaigns/v1',profile=profile,validator=validator,campaigns=rows,summary=tally(rows),
       scope='Development saves and handoffs. Each source is one campaign, not independent episodes. A multi-objective status is separate from victory. This public summary can reproduce counts and field continuity only. Full checkpoint verification stays on the original machine. No measured win rate or training throughput.')
    evaluate(out);return out
if __name__=='__main__':
    x=make(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4:])
    with Path(sys.argv[1]).open('x',encoding='utf8',newline='\n')as h:json.dump(x,h,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=1);h.write('\n')
    print(x['summary'])
