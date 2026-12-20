"""Compare the exported Python regression with the actual C# rating code on prior states."""
from pathlib import Path
import json,argparse,subprocess,statistics
from loadout import dataset,feature
def main():
    p=argparse.ArgumentParser();p.add_argument('data',type=Path);p.add_argument('scratch',type=Path);p.add_argument('checker',type=Path)
    args=p.parse_args();models=Path(__file__).resolve().parents[1]/'models'
    trained=json.loads((models/'loadout.json').read_text())
    coefficients={k:max(-9,min(9,72*u+52*v)) for k,u,v in zip(trained['keys'],trained['outgoing'],trained['health'])}
    states=[];pred=[];stats=0
    for r in dataset(args.data,[]):
        if not r['inscriptions'] or not r['inventory']:continue
        inv=[s for s in r['inventory'] if s]
        count={}
        for item in inv:
            for ins in item.split('|')[1:3]:count[ins]=count.get(ins,0)+1
        inputs={};match=True
        for label in r['inscriptions']:
            name,qty,bonus,effect,breaks=label.split('|')
            inputs[name]=int(effect)
            if int(qty)!=int(bonus)+count.get(name,0):match=False
        if any(name not in inputs for name in count):match=False
        if not match:continue
        groups=len(inputs)
        if groups>=37 or stats:stats+=1
        else:continue
        cur=dict(frame=1,skull=r['skull'],nextSkull=r['partner'],rank=r['tier'],otherRank=r['backup'],difficulty=r['mode'],
              chapter='Chapter'+str(r['chapter']),stage=r['stage'],room=r['room'],slots=r['inventory'],items=[s.split('|')[0] for s in inv],
              hasEssence=bool(r['essence']),essence=r['essence'],upgrades=r['powers'] or [],inscriptions=r['inscriptions'],hp=r['start'],maxHp=r['cap'])
        states.append(json.dumps(cur))
        pred.append(sum(coefficients.get(k,0)*v for k,v in feature(r).items()))
    args.scratch.mkdir(exist_ok=True,parents=True)
    file=args.scratch/'kits.jsonl'
    file.write_text('\n'.join(states)+'\n',encoding='utf8')
    runs=subprocess.run([args.checker,models/'pool.json','-',file,models/'loadout.json',models/'market.json',models/'progression.json'],capture_output=True,check=True)
    vals=[json.loads(s) for s in runs.stdout.splitlines()]
    assert len(vals)==len(states) and len(states)>10
    error=[abs(q['value']-v) for q,v in zip(vals,pred)]
    rich=sum(x['rich']>0 for x in vals)
    result=dict(states=len(states),upgrade_budgets=len(states)*281,mean_error=statistics.mean(error),max_error=max(error),rolls_allowed_at_9500=rich,rolls_allowed_at_360=sum(x['poor']>0 for x in vals))
    print(result)
    (args.scratch/'loadout_parity.json').write_text(json.dumps(result,indent=1),encoding='utf8')
    assert max(error)<.0002 and 0<rich<len(states)
if __name__=='__main__':main()
