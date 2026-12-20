"""Explain only observed balance changes. A paid request requires both the recorded
interact button and an amount matching the requested currency in the same room."""
from pathlib import Path
from collections import Counter
import struct,json,bisect,gzip,sys
from pilot.receipts import decisions,examine
KINDS={'Gold':'gold','DarkQuartz':'darkQuartz'}
def unit(b):
    # CollectorReroll spends gold in the installed build. Early logs captured
    # its cost but did not include the optional currency string.
    return b.get('currency') or ('Gold' if b.get('kind')=='CollectorReroll' else '')
class MoneyTrail:
    def __init__(self,directory):
        self.home=Path(directory)
        self.opening=json.loads((self.home/'entry.json').read_bytes())
        self.wallet={name:dict(start=self.opening.get(key,0),inflow=0,debits=0,end=self.opening.get(key,0),lines=[])for name,key in KINDS.items()}
        self.actions=(self.home/'actions.bin').read_bytes()
        self.req=decisions(self.home)
        self.times=[q['frame']for q in self.req]
        self.last=self.opening
        self.completed=set()
    def held(self,f):
        return f>=0 and f*4+4<=len(self.actions) and bool(struct.unpack_from('<i',self.actions,f*4)[0]&2048)
    @staticmethod
    def group(word):
        return {'Item':'gear','Quintessence':'gear','Weapon':'gear','Essence':'gear','potion':'food','food':'food','unlock':'unlock',
             'glyph':'glyph','enhance':'glyph','inscription':'glyph','refresh':'refresh','rack':'rack','service':'service'}.get(word,'other')
    def match(self,f,s,amount,currency,previous):
        j=bisect.bisect_left(self.times,f)-1
        if j>=0 and 0<f-self.times[j]<=190:
            op=self.req[j];name=op['chosen'][4:];when=op['frame']
            values=[r for r in op.get('bids',[])if r['action']==name and r.get('price')==amount and unit(r)==currency]
            prior=op.get('gold' if currency=='Gold'else 'quartz')
            ref=(when,currency)
            if values and op['room']==s['room'] and prior==previous and ref not in self.completed and self.held(when):
                self.completed.add(ref)
                return (when,self.group(name.split(' ')[0]),name,'button')
        old=self.last
        if old.get('room')==s['room']and old.get('chapter')=='HardmodeCastle' and currency=='DarkQuartz':
            # The production logger records a build plan instead of a purchase request
            # in the castle. Bind the focused live device to the key that was sent.
            for i,name in enumerate(old.get('objectNames')or []):
                if not name.startswith('ManufacturingMachineInteractive/')or i>=len(old.get('prices')or []):continue
                if old['prices'][i]!=amount or i>=len(old.get('objectIds')or []):continue
                if old.get('interacting')!=old['objectIds'][i] and not old['objects'][6*i+4]:continue
                if self.held(old['frame']) and 0<f-old['frame']<=65:
                    return (old['frame'],'opening','skull machine' if '/SkullManufacturingMachine/' in name else 'supply machine','device')
        return (None,'unmatched','','')
    def update(self,s):
        for name,key in KINDS.items():
            if key not in s:continue
            a=self.wallet[name];n=s[key];previous=a['end'];change=n-previous
            if change>0:a['inflow']+=change
            if change<0:
                debit=-change;t=s['frame'];stamp,kind,choice,proof=self.match(t,s,debit,name,previous)
                a['debits']+=debit
                a['lines'].append(dict(frame=t,room=s['room'],amount=debit,before=previous,after=n,button=stamp,kind=kind,action=choice,proof=proof))
            a['end']=n
        self.last=s
    def finish(self,last,receipts):
        self.update(last)
        proof={(q['frame'],q['request']):q['confirmed']for q in receipts}
        for a in self.wallet.values():
            if a['start']+a['inflow']-a['debits']!=a['end'] or a['debits']!=sum(q['amount']for q in a['lines']):raise ValueError('货币收支不符')
            for q in a['lines']:
                if q['button'] and proof.get((q['button'],q['action']))=='yes':q['proof']='observed'
            a['matched']=sum(q['amount']for q in a['lines']if q['proof'])
            a['other']=a['debits']-a['matched']
        return self.wallet
def summarize(path):
    path=Path(path)
    trail=MoneyTrail(path)
    with gzip.open(path/'states.jsonl.gz','rb')as f:
        for line in f:trail.update(json.loads(line))
    return trail.finish(json.loads((path/'latest.json').read_bytes()),examine(path))
if __name__=='__main__':
    for arg in sys.argv[1:]:
        print(json.dumps(dict(trial=Path(arg).name,balances=summarize(arg)),ensure_ascii=False))
