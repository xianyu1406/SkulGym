"""Plan from game facts and a goal. There is no episode list or player identifier.

Reachability is separate from execution. The shortest path predicts possible
future starts. Only the game can change the facts used at the next decision.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from heapq import heappush, heappop
from functools import lru_cache
import math
from .config import CAPS
from .career import packs
from .options import TECH,STYLES

LIMIT=10
class InconsistentGoal(ValueError):
    pass

@dataclass(frozen=True,slots=True)
class Goal:
    # clear=None leaves story level unconstrained; -1 is normal.
    clear:int|None=None
    dark:int|None=None
    emperor:bool=False
    rescue:int=0
    equipment:str='curated'
    targets:tuple[str,...]=()
    exclude:tuple[str,...]=()
    challenge:int|None=None
    style:str='auto'
    witch_cap:tuple[int,...]|None=None
    emphasis:str='balanced'
    devices:str|tuple[str,...]='auto'
    buy_talents:bool=True
    def __post_init__(self):
        if type(self.buy_talents)is not bool:raise InconsistentGoal('升级开关必须为布尔值')
        for k,b in ((self.clear,-1),(self.dark,0),(self.challenge,-1)):
            if k is not None and(type(k)is not int or not b<=k<=LIMIT):raise InconsistentGoal('目标难度不在可用范围')
        if type(self.rescue)is not int or not 0<=self.rescue<=15 or type(self.emperor)is not bool:
            raise InconsistentGoal('人物或首领目标无效')
        if self.equipment not in ('collect','curated','targets','hold')or self.emphasis not in ('balanced','time','survival','collection'):
            raise InconsistentGoal('目标或解锁策略无效')
        if (self.equipment=='targets')!=bool(self.targets):raise InconsistentGoal('指定装备策略需要非空清单')
        if self.witch_cap is not None and(len(self.witch_cap)!=12 or any(type(v)is not int or v<0 or v>c for v,c in zip(self.witch_cap,CAPS))):
            raise InconsistentGoal('天赋限制不合法')
        if not isinstance(self.style,str)or self.style not in STYLES:raise InconsistentGoal('未知构筑风格')
        if isinstance(self.devices,tuple):
            if any(not isinstance(n,str)or n not in {row[0]for row in TECH} for n in self.devices)or len(set(self.devices))!=len(self.devices):
                raise InconsistentGoal('指定的科技名称无效或重复')
        elif self.devices not in ('auto','all','keep'):raise InconsistentGoal('未知科技策略')
        for field in ('targets','exclude'):
            for item in getattr(self,field):
                if not isinstance(item,str)or not item.strip()or ',' in item or '\n'in item: raise InconsistentGoal('装备描述无效')
        if self.challenge is not None and self.challenge<0 and (self.emperor or self.dark is not None):raise InconsistentGoal('普通单局不能进入额外章节')
    @classmethod
    def parse(cls,data):
        rest=dict(data)
        if isinstance(rest.get('devices'),list):rest['devices']=tuple(rest['devices'])
        for k in ('targets','exclude','witch_cap'):
            if rest.get(k)is not None:
                if not isinstance(rest[k],(tuple,list)):raise InconsistentGoal(k+' 需要数组')
                rest[k]=tuple(rest[k])
        return cls(**rest)

@dataclass(frozen=True,slots=True)
class World:
    tutorial:bool
    continued:bool
    normal:bool
    highest:int
    wins:int
    selected:int
    mode:bool
    allies:int
    witch:tuple[int,...]
    quartz:int
    owned:frozenset[str]
    missing:frozenset[str]
    locked:frozenset[str]
    available:int
    active:int
    hidden:int
    emperor:bool
    clues:int
    health:int
    chapter:int
    at:tuple[int,...]
    @classmethod
    def observe(cls,x):
        if x.get('schema')!=1:raise ValueError('不支持当前观测版本')
        def boolean(k):
            if type(x[k])is not bool:raise ValueError(k)
            return x[k]
        def number(k,lo=0,hi=2**31-1):
            if type(x[k])is not int or not lo<=x[k]<=hi:raise ValueError(k)
            return x[k]
        def items(k):
            a=x[k]
            if not isinstance(a,list) or any(not isinstance(t,str)or '|'not in t for t in a):raise ValueError(k)
            return frozenset(a)
        owned=items('unlocked');potential=items('missing');unavailable=items('unavailable')
        if owned&potential or owned&unavailable or potential&unavailable:raise ValueError('装备归属冲突')
        levels=tuple(x['witch'])
        if len(levels)!=12 or any(type(n)is not int or n<0 or n>limit for n,limit in zip(levels,CAPS)):raise ValueError('魔女天赋')
        # Current bridges expose the independent ending key. Archived observations
        # predate that key and retain their original interpretation for replay.
        king=boolean('emperor')
        if 'emperorEnding'in x:king=boolean('emperorEnding')
        return cls(boolean('tutorial'),boolean('continued'),boolean('normalEnding'),number('highestMirror',-1,LIMIT),
            number('mirrorWins'),number('selectedMirror',0,LIMIT),boolean('mirrorMode'),number('rescued',0,15),levels,
            number('darkQuartz'),owned,potential,unavailable,number('availableFlags'),number('activeFlags'),
            number('hiddenLevel',-1,LIMIT),king,number('clues',0,63),number('health',-1),
            number('chapterIndex',-1),tuple(number(k,-1)for k in ('stageIndex','pathIndex','nodeIndex')))
    @property
    def current(self):return self.selected if self.mode else -1
    @property
    def cap(self):return min(self.highest+1,LIMIT)if self.normal else -1
    def choices(self,raw):
        all_keys=self.owned|self.missing|self.locked;names={}
        for k in all_keys:names.setdefault(k.split('|')[-1].casefold(),[]).append(k)
        ids={k.casefold():k for k in all_keys}
        out=set()
        for x in raw:
            key=x.casefold()
            if key in ids:out.add(ids[key])
            elif key in names and len(names[key])==1:out.add(names[key][0])
            else:raise InconsistentGoal('未知或有歧义的装备 '+x)
        return frozenset(out)

@dataclass(frozen=True,slots=True)
class Step:
    difficulty:int
    ending:str
    intent:str
    relative_cost:float

@dataclass(frozen=True,slots=True)
class Decision:
    action:str
    next:Step|None
    route:tuple[Step,...]
    reasons:tuple[str,...]
    missing:tuple[str,...]
    exclusions:tuple[str,...]
    unresolved_allies:int
    goal_met:bool
    def dump(self):return asdict(self)

# Costs are relative planning preferences. They are never reported as
# measured times or clear probabilities.
def price(world:World,goal:Goal,level:int,ending:str)->float:
    danger=(level+1)/11
    buffer=sum(world.witch)/sum(CAPS)+.22*world.active.bit_count()/13
    risk={'time':.6,'balanced':1.,'collection':.95,'survival':1.8}[goal.emphasis]
    route=1.+.20*danger
    if ending!='mirror':route+=.18 if ending=='dark' else .31 if ending=='emperor' else .46
    return round(route*(1+risk*danger**1.4/(.6+buffer)),5)

def _ending(world,goal,level):
    if level<0 or world.wins<2:return 'mirror'
    dark=goal.dark is not None and goal.dark<=level and (goal.challenge is not None or world.hidden<goal.dark)
    king=goal.emperor and (goal.challenge is not None or not world.emperor)
    return 'secret' if dark and king else 'dark' if dark else 'emperor' if king else 'mirror'

@dataclass(frozen=True,slots=True)
class Requirements:
    """Current persistent facts. A completed single-run challenge needs its own receipt."""
    missing:tuple[str,...]
    exclusions:tuple[str,...]
    unresolved_allies:int
    story:bool
    dark:bool
    emperor:bool

    @property
    def complete(self)->bool:
        return self.story and self.dark and self.emperor and not self.missing and not self.unresolved_allies


def requirements(world:World,goal:Goal)->Requirements:
    denied=world.choices(goal.exclude); targets=world.choices(goal.targets)
    if targets&denied:raise InconsistentGoal('目标装备和禁止解锁清单冲突')
    if targets&world.locked:raise InconsistentGoal('目标装备需要当前未开放的内容')
    if goal.witch_cap and any(a>b for a,b in zip(world.witch,goal.witch_cap)):
        raise InconsistentGoal('存档中已购买的天赋超过限制，不会自动降级')
    # An indivisible altar must not be used to acquire an excluded or
    # unrequested member. The launcher presents these as whole bundles.
    if goal.equipment in ('collect','targets'):
        for group in packs()[1].values():
            possible=world.missing.intersection(group)
            if not possible:continue
            if goal.equipment=='targets' and possible&targets and possible-targets:
                raise InconsistentGoal('这些装备由祭坛整套解锁，请同时选择 '+', '.join(sorted(possible-targets)))
            if denied.intersection(group) or world.locked.intersection(group):
                if targets&possible:raise InconsistentGoal('目标祭坛包含不可解锁或被排除的装备')
                denied=denied|possible
    left=tuple(sorted((world.missing-denied) if goal.equipment=='collect' else targets-world.owned))
    absent=goal.rescue&~world.allies
    story=goal.clear is None or (world.normal and world.highest>=goal.clear)
    dark=goal.dark is None or world.hidden>=goal.dark
    king=not goal.emperor or world.emperor
    return Requirements(left,tuple(sorted(denied)),absent,story,dark,king)


def plan(world:World,goal:Goal)->Decision:
    facts=requirements(world,goal)
    left,denied,absent=facts.missing,facts.exclusions,facts.unresolved_allies
    story,dark,king=facts.story,facts.dark,facts.emperor
    def answer(action,path=(),why=()):
        return Decision(action,path[0]if path else None,tuple(path),tuple(why),left,denied,absent,action=='done')
    def move(level,ending,reason):return Step(level,ending,reason,price(world,goal,level,ending))
    if facts.complete and goal.challenge is None:return answer('done',why=('当前游戏记录已经满足目标',))
    if goal.challenge is not None:
        if goal.challenge>world.cap or (goal.clear is not None and goal.clear>goal.challenge and not story):
            return answer('conflict',why=('指定的单局难度尚不可用或不足以完成目标',))
        if (goal.dark is not None or goal.emperor) and (world.wins<2 or goal.dark is not None and goal.challenge<goal.dark):
            return answer('conflict',why=('额外首领的开放条件或目标难度不满足',))
    if world.continued:
        if goal.challenge is not None and goal.challenge!=world.current:
            return answer('conflict',why=('未完对局的难度与指定挑战不同，保留原有进度',))
        ending=_ending(world,goal,world.current)
        return answer('resume',(move(world.current,ending,'current'),),('保留当前生命、头骨、装备和房间进度','结算后从新的原生存档重新规划'))
    if not world.tutorial:
        return answer('start',(move(-1,'mirror','tutorial'),),('游戏尚未完成教学，先由实际教学流程进入城堡',))
    if goal.challenge is not None:
        level=goal.challenge
        return answer('start',(move(level,_ending(world,goal,level),'challenge'),),('按指定难度执行一次合法挑战',))
    if story and dark and king:
        # Normal castle allies and field rescues are not present on every
        # route. No projected rescue is ever credited as a real one.
        if absent:return answer('start',(move(-1,'mirror','rescue'),),('仍有伙伴未获救，选择可以发现救援机会的普通路线',))
        opportunities=[]
        for tier in range(-1,world.cap+1):
            wallet=world.quartz
            earning=1.+min(1.5,2/(1+wallet/1000))*(tier+1)/11
            if tier>=0:earning*=1.+.2*min(1,world.active.bit_count()/5)
            opportunities.append((price(world,goal,tier,'mirror')/earning,tier))
        best=min(opportunities)[1]
        return answer('start',(move(best,'mirror','collect'),),('根据未解锁集合、魔石储备和当前可选路线安排下一次收集',))
    # A small graph of actual unlock preconditions. No fixed route, no saved
    # itinerary. Only forecast progress that this transition could unlock.
    initial=(world.normal,world.highest,min(2,world.wins),dark,king)
    seq=0;queue=[(0.,seq,initial,())];distance={initial:0.}
    while queue:
        cost,_,node,route=heappop(queue)
        if cost!=distance[node]:continue
        normal,seen,wins,got_dark,got_king=node
        ready=goal.clear is None or normal and seen>=goal.clear
        if ready and got_dark and got_king:
            why=['仅使用当前存档已经开放的难度','路线仅供预估，每次结算重新识别']
            if absent:why.append('保留救援任务，进入普通路线时优先处理')
            if left:why.append('沿途评估目标装备和长期购买力')
            return answer('start',route,why)
        legal=range(-1,min(LIMIT,seen+1)+1 if normal else 0)
        for tier in legal:
            options=['mirror']
            if wins>=2 and tier>=0:
                if not got_dark and tier>=goal.dark:options.append('dark')
                if not got_king:options.append('emperor')
                if len(options)==3:options.append('secret')
            for ending in options:
                nxt=(normal or tier==-1,max(seen,tier),min(2,wins+int(tier>=0)),
                     got_dark or ending in ('dark','secret'),got_king or ending in ('emperor','secret'))
                if nxt==node:continue
                step=move(tier,ending,'unlock'if tier>world.cap or not normal else 'objective')
                new=cost+step.relative_cost
                if new>=distance.get(nxt,math.inf):continue
                seq+=1;distance[nxt]=new
                heappush(queue,(new,seq,nxt,route+(step,)))
    return answer('conflict',why=('根据当前开放规则未找到可达路线',))
