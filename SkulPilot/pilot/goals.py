"""Independent evidence of reaching, fighting and clearing optional bosses."""
from __future__ import annotations
import re
ROUTES={(False,False):'mirror',(True,False):'dark',(False,True):'emperor',(True,True):'secret'}
LABELS={'mirror':'本体结算','dark':'仅黑暗小骨','emperor':'仅皇帝','secret':'黑暗小骨和皇帝'}
def route(dark,emperor):return ROUTES[bool(dark),bool(emperor)]
class Quest:
    def __init__(self,entry):
        self.dm=entry['difficulty'];self.entry=entry
        self.mask=entry.get('clues',0);self.clues=[];self.anomalies=[]
        self.start=self.door=self.met=self.hidden=self.emperor=None
        self.engaged={};self.down={}
    def sample(self,s):
        if self.dm<0:return
        f=s['frame'];ch=s.get('chapter','')
        mask=s.get('clues',0)
        if (mask|self.mask)!=mask or not 0<=mask<=63:
            if 'clues_changed' not in self.anomalies:self.anomalies.append('clues_changed')
        for j in range(6):
            if mask&(1<<j) and not self.mask&(1<<j):
                self.clues.append(dict(index=j,chapter=ch,frame=f,room=s['room'],map=s['map']))
        self.mask=mask
        if ch!='HardmodeChapter6':return
        if self.start is None:self.start=f
        if s.get('hiddenDoor') and self.door is None:self.door=f
        if s.get('hiddenSeen') and self.met is None:self.met=f
        if s.get('hiddenClear',-1)>=self.dm and not self.entry.get('hiddenClear',-1)>=self.dm and self.hidden is None:self.hidden=f
        if s.get('emperorCleared') and not self.entry.get('emperorCleared') and self.emperor is None:self.emperor=f
        for enemy in s.get('enemyNames') or []:
            if enemy.startswith(('DarkSkul','Alexander')):self.engaged.setdefault(enemy,f)
        for event in s.get('deaths') or []:
            pieces=event.split('|')
            if len(pieces)>=2 and pieces[0]=='Boss' and pieces[1].startswith(('DarkSkul','Alexander')):
                self.down.setdefault(pieces[1],f)
    def receipt(self,goal,mirror,won,valid):
        ok=bool(mirror and valid and self.start is not None and self.entry.get('clues',0)==0)
        unlocked=self.mask==63 and len(self.clues)==6 and {q['index'] for q in self.clues}==set(range(6)) and not self.anomalies
        order=lambda first,second,last:first in self.down and second in self.down and last is not None and self.down[first]<=self.down[second]<=last+2
        dark=bool(ok and unlocked and self.door is not None and self.met is not None and self.hidden is not None and
            max(self.door,self.met)<=self.hidden and order('DarkSkul1','DarkSkul2',self.hidden))
        emperor=bool(ok and self.emperor is not None and order('Alexander1','Alexander2_Heart',self.emperor))
        duo=bool(dark and emperor and self.hidden<self.emperor)
        achieved=bool({'mirror':won,'dark':dark and not emperor,'emperor':won and emperor and not dark,'secret':won and duo}.get(goal,False))
        return dict(goal=goal,goal_met=achieved,clues=self.clues,mask=self.mask,chapter6=self.start,door=self.door,seen=self.met,encounters=self.engaged,
                    boss_receipts=self.down,hidden_credit=self.hidden,emperor_credit=self.emperor,dark=dark,emperor=emperor,both=duo,notes=self.anomalies)
def store_ending(value,prior,audit):
    saved={k:v.copy()for k,v in prior.get('endings',{}).items()}
    proof=audit.get('quest')or{}
    for tag in ('dark','emperor','both'):
        if proof.get(tag):
            history=saved.setdefault(str(audit['mode']),{})
            history.setdefault(tag,dict(run=audit['name'],policy=audit['policy']))
    if saved:value['endings']=saved

