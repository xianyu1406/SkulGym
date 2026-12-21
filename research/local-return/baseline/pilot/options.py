"""Player-facing loadout choices. The game itself supplies the unlock table on reset."""
import json,math
from pilot.config import CAPS,TRAITS,witch_levels
TECH=(
    ('SkullManufacturingMachine','头骨制造机',0),
    ('SuppliesManufacturingMachine','补给制造机',0),
    ('OmenAmplifier','预兆放大器',1),
    ('ItemRotationEquipment','道具流通仪',2),
    ('HopeExtractor','希望提取器',3),
    ('HealthAuxiliaryEquipment','生命辅助仪',4),
    ('LuckyMeasuringInstrument','幸运测定仪',5),
    ('InscriptionSynthesisEquipment','刻印合成设备',6),
    ('NextGenerationHopeExtractor','次世代希望提取器',7),
    ('BoneParticleMagnetoscope','骨粒验磁器',8),
    ('GoldenCalculator','金币计算器',8),
    ('AnxietyAccelerator','焦虑加速器',9),
    ('ObservationInstrument','观测仪',10),
)
STYLES={'auto':'自主配装','magic':'法系协同','survive':'生存续航','shield':'护盾优先','ice':'冰冻控制','wolf':'狼人暴击','pike':'长枪冲刺','ghoul':'食尸鬼优先','alchemy':'炼金远程'}
def allowed(dm,cleared=None):
    previous=dm-1 if cleared is None else cleared
    return sum(1<<i for i,(_,_,threshold) in enumerate(TECH) if dm>=0 and threshold<=previous)
def tech_names(mask):
    return [name for i,(name,_,_) in enumerate(TECH) if mask&(1<<i)]
def choose_tech(value,dm,style='auto',cleared=None):
    available=allowed(dm,cleared)
    if value in ('auto','自动'):
        # Skip the omen bias when the desired build favours survival.
        requested=available&~(1<<2) if style in ('shield','survive','ghoul') else available
    elif value in ('all','全部'):requested=available
    elif value in ('none','关闭'):requested=0
    elif isinstance(value,(tuple,list)):
        names={k:i for i,r in enumerate(TECH) for k in r[:2]}
        names.update({'补给品制造机': 1, '凶兆增幅器': 2, '物品轮换装置': 3, '健康辅助装置': 5, '幸运测量仪': 6, '铭刻合成装置': 7, '新一代希望提取器': 8, '骨粒磁力装置': 9, '黄金计算器': 10, '魔镜观测仪': 12})
        if any(k not in names for k in value):raise ValueError('无法识别的魔镜科技')
        requested=sum(1<<i for i in set(names[k] for k in value))
    elif isinstance(value,str) and value.startswith('['):return choose_tech(json.loads(value),dm,style,cleared)
    elif isinstance(value,int) and not isinstance(value,bool):requested=value
    else:requested=int(value,0)
    if requested<0 or requested&~available:raise ValueError('所选科技超出这个开局已解锁的范围')
    return requested
def talents(value,style='auto',budget=None):
    if isinstance(value,str) and value.startswith(('[','{')):value=json.loads(value)
    if value not in ('auto','自动'):return witch_levels(value)
    if budget is None:return CAPS
    if not isinstance(budget,int) or not 0<=budget<=sum(CAPS):raise ValueError('天赋总等级不合法')
    # Optional total-level cap, not a currency cost or a prediction of the live save.
    # Relative preferences for marginal levels. Use an exact integer allocation
    # across 12 level curves. Full-game trials use the uncapped preset.
    magic={'ice':.88,'alchemy':.82,'magic':.88,'auto':.43}.get(style,.12)
    sustain=1.3 if style in ('ghoul','survive','shield') else 1
    speed=1.45 if style in ('wolf','pike') else 1
    value=(.38+magic,.78,.56+magic*.67,1.4*sustain,.38+1-magic,
           1.32*sustain,.87*sustain,2.35,.68*speed,.39,.49*speed,.6)
    dp={0:(0.,())}
    for i,cap in enumerate(CAPS):
        scores=[value[i]*math.log1p(2.2*x/cap)*cap/2.2 for x in range(cap+1)]
        if i==7:scores[1]+=.72
        nxt={}
        for spent,(score,levels) in dp.items():
            for n in range(min(cap,budget-spent)+1):
                candidate=(score+scores[n],levels+(n,))
                if spent+n not in nxt or candidate>nxt[spent+n]:
                    nxt[spent+n]=candidate
        dp=nxt
    return witch_levels(dp[budget][1])
def verify_profile(s,dm,mask):
    actual={(int(v.split('|')[1]),v.split('|')[2],int(v.split('|')[0])) for v in (s['techTable'] or ())}
    expected={(i,name,threshold) for i,(name,_,threshold) in enumerate(TECH)}
    if dm>=0 and actual!=expected:raise ValueError('科技等级表和当前游戏版本不吻合')
    if set(s['tech'] or ())!=set(tech_names(mask)):raise ValueError('科技配置与游戏回读不符 '+str(s['tech']))
    if dm>=0 and set(s['availableTech'] or ())!=set(tech_names(allowed(dm,s['clearedLevel']))):
        raise ValueError('科技解锁条件回读失败')
