"""Generate offline test points from items simultaneously offered in a market."""
import csv,json,argparse,os,sys
from pathlib import Path
from inscription_state import restore
try:from orjson import loads
except ImportError:from json import loads
def snapshots(folder):
    info=loads((folder/'result.json').read_bytes())
    if info['kind']!='dev' or info.get('audited')!=True or info.get('practice') or not (folder/'decisions.jsonl').exists():return
    initial=loads((folder/'entry.json').read_bytes()).get('inscriptions') or []
    rooms={}
    for line in (folder/'progress.jsonl').read_bytes().splitlines():
        s=loads(line)
        if s.get('chapter') and 'BlackMarket' in (s['map'] or ''):rooms[s['room']]=s
    seen=set()
    for l in (folder/'decisions.jsonl').read_bytes().splitlines():
        d=loads(l);s=rooms.get(d['room'])
        if not s or not d.get('slots') or not s['chapter'][-1].isdigit():continue
        offers=[b for b in d.get('bids',[]) if b.get('currency')=='Gold' and b.get('price',0)>0]
        prices=[v for v in offers if v['kind']=='DroppedGear' and v['offer'].startswith('Item|') and len(v['offer'].split('|'))==5]
        if not 2<=len(prices)<=4:continue
        key=(d['room'],tuple(sorted(q['id'] for q in prices)))
        if key in seen:continue
        seen.add(key)
        glyph=[v for v in offers if v['kind']=='InscriptionSynthesisEquipmentSlot' and v['offer'].startswith('Inscription|')]
        state=dict(room=d['room'],map=d['map'],skull=d['skull'],nextSkull=d['backup'],slots=d['slots'],items=d['items'],chapter=s['chapter'],hp=d['hp'],maxHp=d['maxHp'],
             gold=d['gold'],stage=s['stage'],revives=s['revives'],difficulty=info['request']['difficulty'],inscriptions=s.get('inscriptions') or [],hasEssence=bool(s.get('essence')))
        if initial:state['inscriptions']=restore(initial,state['slots'],[v['offer'].split('|')[1]for v in glyph])
        yield dict(state=state,run=folder.name,frame=d['frame'],stock=[v['offer'][5:] for v in prices],fees=[v['price'] for v in prices],
             cash=max(0,d['gold']-d.get('foodReserve',0)),held=[v['offer'].split('|')[1] for v in glyph],glyph=[v['price'] for v in glyph])
if __name__=='__main__':
    root=Path(sys.argv[1]);dest=Path(sys.argv[2]);n=0
    with dest.open('w',encoding='utf8') as f:
        for trial in sorted(root.glob('*/result.json')):
            for case in snapshots(trial.parent):
                f.write(json.dumps(case,ensure_ascii=False,separators=(',',':'))+'\n');n+=1
    print(n,'shelves')

