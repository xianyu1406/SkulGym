"""Windows control panel for the isolated SkulPilot player. No global hotkeys or mouse injection."""
from __future__ import annotations
import ctypes,json,os,sys,re,subprocess,time,math,collections
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox
from pilot.config import TRAITS,CAPS
from pilot.options import TECH,STYLES,allowed,choose_tech,talents
from pilot.wallet import read_wallet,eligible,completed
from moneytrail import unit as monetary_unit
from pilot.sandbox import ROOT,WORK,SOURCE
from pilot.client import running
from journey import level,load_run
from pilot.goals import LABELS,route
from pilot.career import roster,cleared_prefix,opening,empty,packs,collection_summary
POLICIES={'curated':'策略精选','collect':'逐步全收集','targets':'指定清单','hold':'暂停新解锁'}

BG='#10151e';PANEL='#18212e';FIELD='#202d3d';FG='#edf1ef';MUTED='#a8b5c3'
GOLD='#f4cb78';MINT='#5edac0';HOT='#f58d83';BORDER='#334459'
F='Microsoft YaHei UI';MONO='Consolas'
CHOICES=['普通模式']+['魔镜 '+str(n) for n in range(11)]
NAMES={
    'Ghoul':'食尸鬼','GlacialSkull':'冰冻头骨','Skeleton_Shield':'盾兵','Skeleton_Spear':'长枪兵','Skul':'小骨',
    'Alchemist':'炼金术师','Skeleton_Sword':'剑兵','Genie':'精灵','WereWolf':'狼人','GhostRider':'恶灵骑士',
    'Thief':'盗贼','Warrior':'战士','Hunter':'猎人','BombSkul':'自爆兵','Minotaurus':'牛头人',
    'Revenge':'复仇','Fortress':'要塞','Relic':'遗物','Antique':'古董','Brave':'勇气',
    'Heirloom':'传家宝','Arms':'武具','Treasure':'宝物','Artifact':'神器','Mutation':'突变',
    'Wisdom':'智慧','ManaCycle':'魔力循环','AbsoluteZero':'绝对零度','Arson':'纵火','Spoils':'战利品','ArchLich':'大巫妖','Fighter':'格斗家','Gambler':'赌徒','Altar':'祭坛','werewolf':'狼人',
    'RecoveryRoot':'元气恢复之根','DimLightDarkQuartz':'暗淡魔石','HatredStone':'憎恶之石',
    'Glacial':'冰冻','Kobold':'狗头人','Slime':'史莱姆','Succubus':'魅魔','Duel':'决斗'}
NAMES.update({'Brawl':'乱斗','Manatech':'魔工学','Masterpiece':'名作','Misfortune':'厄运','HiddenBlade':'暗器','SunAndMoon':'日月','Rapidity':'迅速','Bone':'骨头','Poisoning':'中毒','Heritage':'传承','Strike':'强击','RockStar':'摇滚明星','AquaSkull':'水骨','TheRing':'戒指','Piety':'虔诚','RecklessPosture':'鲁莽姿态','SuperBaby':'超级宝贝','CollectionDesire':'收集癖','KingSlayer':'弑君者','Speed':'速度','Damage':'攻击','Health':'生命','Normal':'普通','Adventurer':'冒险家','Grave':'头骨','Chest':'宝箱','Boss':'首领','Terminal':'中转','Npc':'商店'})
STATUS={'death':'阵亡','stalled':'卡关','victory':'结局事件','user_stop':'已停止','limit':'达到上限','error':'异常','starting':'准备中'}
CAPTIONS={'service':'野外服务','altar':'启动祭坛','return':'返回魔镜','continue':'进入第六章','pair':'开局头骨','start':'起始物资','food':'补充生命','refresh':'刷新货架','unlock':'永久解锁','glyph':'合成铭刻','gate':'选择出口','story':'推进剧情',
    'Item':'购买或拾取','salvage':'分解物品','bones':'分解头骨','Weapon':'更换头骨','Quintessence':'替换精华',
    'awaken':'觉醒头骨','dark':'黑暗技能','bone':'骨粉强化','Grave':'挖掘坟墓','Chest':'打开宝箱','BossChest':'打开首领宝箱',
    'TreasureChest':'打开宝物箱','inscription':'铭刻抽取','HardmodeChest':'打开魔镜宝箱','AdventurerGearReward':'领取战利品','potion':'使用药剂','GoldReward':'领取金币'}
def cn(value):
    if not value:return '—'
    if value in NAMES:return NAMES[value]
    a=re.match(r'^(.*)_([234])$',value)
    if a:return NAMES.get(a[1],a[1])+' '+a[2]
    return NAMES.get(value,value)
def caption(tag):
    if not tag:return '—'
    if tag in ('return from mirror','continue run'):return '返回魔镜' if tag.startswith('return') else '进入第六章'
    if tag.startswith(('pair ','start ')):
        label,keys=tag.split(' ',1)
        return CAPTIONS[label]+' · '+' + '.join(cn(k.strip()) for k in keys.split('+'))
    if tag.startswith('visit '):return '拜访 · '+cn(tag.split(' ',1)[1]) if tag!='visit expansion'else'进入已拥有的神话扩展'
    if tag.startswith('receive '):
        val=tag.split(' ',1)[1]
        return '领取 · '+cn(val.split('|')[1] if '|' in val else val.split(' ')[-1])
    if tag.startswith(('select altar ','evaluate altar ')):return '比较祭坛 · '+cn(tag.split(' ')[-1])
    if tag=='return from altar':return '从祭坛回到主线'
    if tag=='rack refresh':return '刷新幸运测定仪'
    if tag.startswith('dark power '):return '黑暗技能 · '+cn(tag[11:])
    if tag.startswith('bone '):return '骨粉强化 · '+cn(tag[5:])
    x=tag.split(' ',1)
    return CAPTIONS.get(x[0],x[0])+(' · '+cn(x[1].strip()) if len(x)>1 and x[1].strip() else '')
def fetch(p,default=None):
    try:return json.loads(p.read_text(encoding='utf8'))
    except (ValueError,OSError):return default
def last_json(p):
    try:
        with p.open('rb') as f:
            f.seek(max(0,p.stat().st_size-48000));lines=f.read().splitlines()
        for line in reversed(lines[-3:]):
            try:return json.loads(line)
            except ValueError:continue
    except OSError:pass
    return {}
def label(p,text='',fg=FG,size=10,bold=False,**kw):
    return tk.Label(p,text=text,bg=p['bg'],fg=fg,font=(F,size,'bold' if bold else 'normal'),anchor='w',**kw)
def panel(p,color=PANEL,**kw):
    return tk.Frame(p,bg=color,**kw)
def button(p,text,cmd,primary=False):
    return tk.Button(p,text=text,command=cmd,font=(F,10,'bold' if primary else 'normal'),fg=BG if primary else FG,
        bg=MINT if primary else FIELD,activebackground=GOLD,activeforeground=BG,disabledforeground='#627487',
        bd=0,relief='flat',cursor='hand2',padx=15,pady=7)
def check(p,text,var,cmd=None):
    return tk.Checkbutton(p,text=text,variable=var,command=cmd,font=(F,10),fg=FG,bg=p['bg'],activeforeground=MINT,
        activebackground=p['bg'],bd=0,selectcolor=FIELD,anchor='w',padx=5,pady=5,disabledforeground='#76879b')
def entry(p,v,width=12):
    return tk.Entry(p,textvariable=v,width=width,font=(F,11),bg=FIELD,fg=FG,insertbackground=MINT,relief='flat',
        highlightcolor=MINT,highlightbackground=BORDER,highlightthickness=1)
def field(p,name,v,choices=None,w=18):
    q=panel(p);q.pack(fill='x',pady=(1,9))
    label(q,name,MUTED,9).pack(fill='x',pady=(0,4))
    c=ttk.Combobox(q,textvariable=v,values=choices,width=w,state='readonly',font=(F,10)) if choices else entry(q,v,w)
    c.pack(fill='x',ipady=3)
    return c
class App:
    def __init__(self,root):
        self.root=root
        # Tk adopts the Windows scale. Keep essential controls visible when
        # the same panel is opened at the minimum window height.
        scaling=float(root.tk.call('tk','scaling'))
        root.tk.call('tk','scaling',min(scaling,1.55))
        root.title('SkulPilot   ·   小骨单机研究台')
        root.configure(bg=BG);root.minsize(990,685)
        root.geometry(f'{min(1150,max(990,root.winfo_screenwidth()-95))}x{min(780,max(655,root.winfo_screenheight()-100))}')
        s=ttk.Style(root);s.theme_use('clam')
        s.configure('TCombobox',fieldbackground=FIELD,background=FIELD,arrowcolor=MINT,foreground=FG,bordercolor=BORDER,padding=4)
        s.map('TCombobox',fieldbackground=[('readonly',FIELD)],foreground=[('readonly',FG)],selectbackground=[('readonly',FIELD)],selectforeground=[('readonly',FG)])
        s.configure('Treeview',fieldbackground=PANEL,background=PANEL,foreground=FG,rowheight=25,borderwidth=0,font=(F,9))
        s.map('Treeview',background=[('selected','#2b554e')])
        s.configure('Treeview.Heading',background=FIELD,foreground=MUTED,font=(F,9,'bold'),borderwidth=0)
        s.configure('Vertical.TScrollbar',troughcolor=BG,background=BORDER,arrowcolor=MUTED)
        root.option_add('*TCombobox*Listbox.background',FIELD);root.option_add('*TCombobox*Listbox.foreground',FG)
        self.settings=WORK/'panel.config.json'
        cfg=fetch(self.settings,{})
        self.mode=tk.StringVar(value=cfg.get('mode','魔镜 10'));self.style=tk.StringVar(value=cfg.get('style','自主配装'))
        self.profile=tk.StringVar(value=cfg.get('profile','selected'));self.seed=tk.StringVar();self.count=tk.StringVar(value='1')
        self.display=tk.StringVar(value=cfg.get('display','后台加速'));self.use_risk=tk.BooleanVar(value=cfg.get('risk',True))
        self.ladder=tk.BooleanVar(value=False)
        self.carry=tk.BooleanVar(value=cfg.get('earned_tech',False));self.autotech=tk.BooleanVar(value=cfg.get('ai_tech',True));self.curated=tk.BooleanVar(value=cfg.get('curated',True));self.ban=tk.StringVar(value=cfg.get('ban',''))
        self.init_begin(cfg)
        self.techVars=[tk.BooleanVar() for row in TECH];self.savedTech=cfg.get('technology',{})
        self.traitVars=[tk.IntVar(value=n) for n in cfg.get('traits',CAPS)]
        self.level_budget=tk.StringVar(value=str(cfg.get('level_budget',sum(CAPS))))
        self.proc=self.log=None;self.own=None;self.current=None;self.follow=True;self.last_refresh=0;self.shown=None
        self.wallet=tk.StringVar();self.status=tk.StringVar(value='就绪');self.notice=tk.StringVar(value='独立 AI 档案  ·  正式存档保持隔离')
        self.mode.trace_add('write',self.update_tech);self.style.trace_add('write',self.update_tech);self.profile.trace_add('write',self.show_wallet)
        header=panel(root,BG);header.pack(fill='x',padx=23,pady=(13,10))
        label(header,'SkulPilot',MINT,20,True).pack(side='left')
        label(header,'   /   小骨单机研究台',MUTED,11).pack(side='left',pady=(7,0))
        self.native_desk=None
        button(header,'原生存档 · 自主游玩',self.native,True).pack(side='right',padx=(14,0))
        label(header,fg=GOLD,size=10,textvariable=self.status).pack(side='right')
        body=panel(root,BG);body.pack(fill='both',expand=True,padx=23,pady=(2,8))
        sidebar=panel(body,width=248);sidebar.pack(side='left',fill='y',padx=(0,14));sidebar.pack_propagate(False)
        shell=panel(sidebar);shell.pack(side='top',fill='both',expand=True,padx=15,pady=(12,8))
        field(shell,'挑战难度',self.mode,CHOICES)
        field(shell,'构筑倾向',self.style,list(STYLES.values()))
        field(shell,'运行方式',self.display,['后台加速','窗口观看 · 60 帧'])
        known=sorted(p.stem for p in (WORK/'profiles').glob('*.json') if re.fullmatch('[a-zA-Z0-9_-]{1,70}',p.stem) and not p.stem.startswith(('trial-','acct-','research','line-')))
        self.profile_select=field(shell,'AI 档案名 · 可输入新名称',self.profile,list(dict.fromkeys(['selected','verified','fresh',*known])))
        self.profile_select.configure(state='normal')
        self.walletLabel=label(shell,size=9,fg=GOLD,textvariable=self.wallet,wraplength=210,justify='left')
        self.walletLabel.pack(fill='x',pady=(0,8))
        pair=panel(shell);pair.pack(fill='x')
        left=panel(pair);left.pack(side='left',fill='x',expand=True,padx=(0,6));right=panel(pair);right.pack(side='left')
        field(left,'种子 · 留空随机',self.seed,w=11);field(right,'局数',self.count,w=4)
        self.play=button(shell,'开始挑战',self.start,True);self.play.pack(fill='x',pady=(10,5))
        self.stop=button(shell,'安全停止',self.request_stop);self.stop.pack(fill='x');self.stop['state']='disabled'
        pages=panel(body,BG);pages.pack(side='left',fill='both',expand=True)
        tabs=panel(pages,BG);tabs.pack(fill='x',pady=(0,9))
        self.pages={};self.tabs={}
        for name in ('出发设置','天赋与策略','魔镜科技','永久解锁','逐级挑战','实战观察','历史复盘'):
            b=button(tabs,name,lambda k=name:self.select(k));b.configure(padx=7);b.pack(side='left',padx=(0,6))
            self.tabs[name]=b;self.pages[name]=panel(pages)
        self.create_begin(self.pages['出发设置'])
        self.create_traits(self.pages['天赋与策略']);self.create_tech(self.pages['魔镜科技'])
        self.create_unlocks(self.pages['永久解锁']);self.create_journey(self.pages['逐级挑战'])
        self.create_live(self.pages['实战观察']);self.create_history(self.pages['历史复盘'])
        footer=panel(root,BG);footer.pack(fill='x',padx=23,pady=(2,11))
        label(footer,fg=MUTED,size=9,textvariable=self.notice).pack(side='left')
        label(footer,'STEAM   20492693   /   LOCAL',MUTED,9).pack(side='right')
        self.update_tech();self.show_wallet();self.begin_changed();self.select('出发设置')
        root.protocol('WM_DELETE_WINDOW',self.quit);root.after(350,self.tick)
    def addons(self):
        entries,groups=packs()
        pop=tk.Toplevel(self.root);pop.title('神话祭坛 · 组合与档案');pop.configure(bg=BG);pop.geometry('810x530')
        pop.minsize(766,504);pop.transient(self.root)
        try:account=read_wallet(self.profile.get())
        except (ValueError,OSError):account={}
        have=set(account.get('unlocked',[]));available=set(account.get('availablePacks',[]))
        top=panel(pop,BG);top.pack(fill='x',padx=22,pady=(17,6))
        label(top,'神话祭坛',MINT,16,True).pack(side='left')
        label(top,'    独立档  /  '+self.profile.get()[:24],MUTED,10).pack(side='left')
        label(top,'已入池 '+str(len(have&set(entries)))+' / '+str(len(entries)),GOLD,10,True).pack(side='right')
        note='游戏已确认该档可用的扩展范围。' if available else '尚无授权回读。运行时由游戏判断是否拥有扩展。'
        label(pop,note+'只有逐步全收集模式会尝试祭坛。',MUTED,10,wraplength=731,justify='left').pack(fill='x',padx=22,pady=(0,10))
        skip={x.casefold() for x in self.exclusions()};toggles={}
        for k,values in groups.items():
            card=panel(pop);card.pack(fill='x',padx=22,pady=3)
            v=tk.BooleanVar(value=not any(name.split('|')[-1].casefold()in skip for name in values))
            toggles[k]=v
            box=panel(card);box.pack(side='left',fill='y',padx=8,pady=7)
            check(box,'允许',v).pack(side='left')
            stripe=panel(card);stripe.pack(side='left',fill='both',expand=True,pady=5)
            label(stripe,entries[k]['label']+'   '+k.split('|')[-1],FG,10,True).pack(fill='x')
            label(stripe,'  ·  '.join(entries[x]['label']for x in values[1:]),MUTED,9,wraplength=450).pack(fill='x')
            n=sum(q in have for q in values)
            label(card,'已入池' if n==5 else f'已收集 {n}/5',MINT if n==5 else GOLD,10,True).pack(side='right',padx=11)
        def apply():
            managed={key.split('|')[-1].casefold()for key in entries}
            keep=[n for n in self.exclusions() if n.casefold()not in managed]
            for k,v in toggles.items():
                if not v.get():keep.extend(ident.split('|')[-1]for ident in groups[k])
            self.ban.set(','.join(sorted(set(keep))));self.refresh_begin();self.refresh_pool();pop.destroy()
        bottom=panel(pop,BG);bottom.pack(fill='x',padx=22,pady=(12,8))
        button(bottom,'保存组合',apply,True).pack(side='right')
        button(bottom,'返回',pop.destroy).pack(side='right',padx=(8,8))
        label(bottom,'每次解锁一个头骨和四件装备。已获得的内容会保留。',MUTED,9,wraplength=453,justify='left').pack(side='left')
        return pop

    def init_begin(self,cfg):
        self.earned=tk.BooleanVar(value=bool(cfg.get('earned_mode',False)))
        self.choose_dark=tk.BooleanVar(value=bool(cfg.get('dark',False)))
        self.choose_emperor=tk.BooleanVar(value=bool(cfg.get('emperor',False)))
        self.witch_limit=tk.StringVar(value=cfg.get('witch_limit',''))
        self.catalog=roster()
        ids={v['id'] for v in self.catalog.values()}
        self.goals=set(cfg.get('planned_gear',[]))&ids
        self.preunlocked=set(cfg.get('starting_pool',[]))&ids
        policy=cfg.get('collection_policy','curated' if self.curated.get()else 'hold')
        self.gear_policy=tk.StringVar(value=POLICIES.get(policy,POLICIES['curated']))
        self.start_detail=tk.StringVar();self.setting_note=tk.StringVar();self.gear_note=tk.StringVar()
        self.friend_status=tk.StringVar();self.talent_resume=tk.StringVar();self.launch_alert=tk.StringVar()
    def gear_code(self):
        return next((k for k,v in POLICIES.items()if self.gear_policy.get()==v),'curated')
    def mission(self):
        return route(self.choose_dark.get(),self.choose_emperor.get())
    def fresh_profile(self):
        self.earned.set(True);self.ladder.set(False);self.carry.set(False)
        self.seed.set('');self.preunlocked.clear()
        for j in range(1,10001):
            tag='journey'+str(j).zfill(3)
            if not (WORK/'profiles'/(tag+'.json')).exists()and not(WORK/'expeditions'/(tag+'.json')).exists():break
        else:raise ValueError('请指定新的档案名')
        self.profile.set(tag);self.levels(CAPS);self.witch_limit.set('')
        self.gear_policy.set(POLICIES['collect']);self.count.set('12')
        self.begin_changed()
    def make_preset(self):
        for j in range(1,10001):
            tag='setup'+str(j).zfill(3)
            if not (WORK/'profiles'/(tag+'.json')).exists()and not(WORK/'expeditions'/(tag+'.json')).exists():break
        else:raise ValueError('请指定新的档案名')
        self.earned.set(False);self.ladder.set(False);self.carry.set(False);self.profile.set(tag)
        self.preunlocked.clear();self.seed.set('');self.count.set('1');self.begin_changed();self.select('永久解锁')
    def create_begin(self,p):
        header=panel(p);header.pack(fill='x',padx=18,pady=(8,5))
        label(header,'出发设置',MINT,15,True).pack(side='left')
        button(header,'从零建新档',self.fresh_profile,True).pack(side='right')
        button(header,'自定初始装备池',self.make_preset).pack(side='right',padx=8)
        grid=panel(p);grid.pack(fill='x',padx=15)
        for i in range(2):grid.columnconfigure(i,weight=1,uniform='launch')
        card=panel(grid,FIELD);card.grid(row=0,column=0,sticky='nsew',padx=3)
        label(card,'01    成长方式',GOLD,10,True).pack(fill='x',padx=12,pady=(9,2))
        for value,title in [(False,'自由开局，按设定出发'),(True,'从零成长，用实赚魔石加点')]:
            tk.Radiobutton(card,text=title,value=value,variable=self.earned,command=self.begin_changed,font=(F,10),bg=FIELD,fg=FG,selectcolor=BG,activebackground=PANEL,activeforeground=MINT,anchor='w',pady=4,borderwidth=0).pack(fill='x',padx=9)
        row=panel(card,FIELD);row.pack(fill='x',padx=11,pady=(3,9))
        label(row,'每局加点限额',MUTED,9).pack(side='left')
        self.limit_box=entry(row,self.witch_limit,8);self.limit_box.pack(side='left',padx=7,ipady=2)
        label(row,'留空自动',MUTED,9).pack(side='left')
        card=panel(grid,FIELD);card.grid(row=0,column=1,sticky='nsew',padx=3)
        label(card,'02    第六章目标',GOLD,10,True).pack(fill='x',padx=12,pady=(9,2))
        self.boss_boxes=[]
        for title,var in [('黑暗小骨  ·  途中寻找六条线索',self.choose_dark),('皇帝  ·  继续挑战最终战',self.choose_emperor)]:
            ctl=check(card,title,var,self.refresh_begin);ctl.configure(selectcolor=BG);ctl.pack(fill='x',padx=7);self.boss_boxes.append(ctl)
        label(card,fg=MUTED,size=9,textvariable=self.setting_note,wraplength=285,justify='left').pack(fill='x',padx=12,pady=(1,7))
        lower=panel(p);lower.pack(fill='x',padx=18,pady=(7,2))
        label(lower,'03    永久解锁',GOLD,10,True).pack(side='left',padx=(0,11))
        picker=ttk.Combobox(lower,textvariable=self.gear_policy,values=list(POLICIES.values()),font=(F,10),state='readonly',width=21)
        picker.pack(side='left',ipady=3)
        button(lower,'管理装备清单',lambda:self.select('永久解锁')).pack(side='right')
        label(p,fg=MUTED,size=9,textvariable=self.gear_note,wraplength=620,justify='left').pack(fill='x',padx=18,pady=(2,5))
        line=panel(p,FIELD);line.pack(fill='x',padx=18,pady=(0,5))
        label(line,fg=MINT,size=11,bold=True,textvariable=self.start_detail,wraplength=605,justify='left').pack(fill='x',padx=12,pady=(10,3))
        label(line,fg=FG,size=9,textvariable=self.talent_resume,wraplength=602,justify='left').pack(fill='x',padx=12,pady=3)
        label(line,fg=FG,size=9,textvariable=self.friend_status,wraplength=602,justify='left').pack(fill='x',padx=12,pady=(3,9))
        quick=panel(p);quick.pack(fill='x',padx=18)
        for name,action in [('天赋调节',lambda:self.select('天赋与策略')),('零天赋',lambda:self.levels((0,)*12)),('满级上限',lambda:self.levels(CAPS)),('魔镜科技',lambda:self.select('魔镜科技'))]:
            button(quick,name,action).pack(side='left',padx=(0,6))
        label(p,fg=GOLD,size=9,textvariable=self.launch_alert,wraplength=621,justify='left').pack(fill='x',padx=18,pady=(6,3))
        for var in [self.profile,self.mode,self.count,self.witch_limit,self.gear_policy,self.ban,*self.traitVars]:
            var.trace_add('write',self.refresh_begin)
        self.gear_policy.trace_add('write',self.policy_changed)
    def policy_changed(self,*_):
        self.curated.set(self.gear_code()!='hold')
        if hasattr(self,'pool_view'):self.refresh_pool()
    def begin_changed(self,*_):
        if self.earned.get():
            self.ladder.set(False);self.carry.set(False);self.preunlocked.clear()
        self.ladder_changed();self.refresh_begin();self.refresh_pool()
    def refresh_begin(self,*_):
        if not hasattr(self,'boss_boxes'):return
        dm=self.difficulty();e=self.earned.get()
        if dm<0 or self.ladder.get():
            self.choose_dark.set(False);self.choose_emperor.set(False)
        self.limit_box['state']='normal'if e else 'disabled'
        for c in self.boss_boxes:c['state']='normal'if dm>=0 and not self.ladder.get()else 'disabled'
        q=self.mission()
        self.setting_note.set('普通模式没有第六章。' if dm<0 else '传统逐级挑战使用本体结算。' if self.ladder.get() else
            {'mirror':'均不选时，完成第五章后返回。','dark':'击败黑暗小骨并收到凭据后停止。','emperor':'跳过隐藏战，前往皇帝所在区域。','secret':'同一局先打黑暗小骨，再打皇帝。'}[q])
        self.gear_note.set({'curated':'比较长期掉落收益、当局配装和余额。可以暂缓不合适的装备。','hold':'本次暂停新的永久解锁。现有装备池仍然保留。',
            'targets':f'只考虑所选 {len(self.goals)} 件，按报价和收益安排顺序。可在永久解锁页增删目标。','collect':'逐步收集商人可解锁的装备。保留个人排除项，优先照顾生存和预算。'}[self.gear_code()])
        try:
            a=read_wallet(self.profile.get())
            stages=cleared_prefix(a);profile=a.get('development',{})
            bits=a.get('rescued',0)
            owned=len(set(a['unlocked'])&set(self.catalog))
            pack_count=len(set(a['unlocked'])&set(a.get('availablePacks',[])))
            actual='、'.join(n for i,n in enumerate(('狐狸','食人魔','德鲁伊','死亡骑士'))if bits&(1<<i))or'暂无'
            next_level=-1 if e and bits!=15 else min(stages,dm)if e else dm
            title=CHOICES[dm+1];levels=[x.get()for x in self.traitVars]
            self.start_detail.set((f'从{CHOICES[next_level+1]}出发    →    {title}    ·    {stages+1}/12 已过'if e else f'{title}    ·    {LABELS[q]}')+f'    ·    最多 {self.count.get() or "—"} 局')
            amount=sum(levels);t=sum(profile.get('levels',[]));mask=sum(1 for v in self.techVars if v.get())
            self.talent_resume.set((f'魔女天赋已购 {t} 级，上限 {amount} 级' if e else f'魔女天赋 {amount}/72 级')+
                f'    ·    目标档科技 {mask} 项    ·    商人装备 {owned}/{len(self.catalog)}'+(f'    ·    自选池 {len(self.preunlocked)} 件'if self.preunlocked else ''))
            self.friend_status.set(f'已解救 {bits.bit_count()}/4    ·    {actual}'+(f'    ·    扩展 {pack_count}/{len(a["availablePacks"])}'if a.get('availablePacks') else ''))
            if dm>=0 and q!='mirror'and dm<2 and not (self.carry.get() and eligible(dm,a,True)>=1):
                self.setting_note.set('较早的魔镜进度可能还没有第六章。')
            if e and not (empty(a)or profile):
                tip='此档已有自由开局进度。请点「从零建新档」或输入已有成长档名。'
            elif not e and profile:tip='这是实赚成长档，请切换为「从零成长」继续。'
            elif self.gear_code()=='targets'and not self.goals:tip='请先在「永久解锁」加入至少一个目标。'
            elif self.preunlocked and not empty(a):tip='自选装备池仅在创建独立新档时生效。当前已建档，将沿用实际拥有的装备。'
            elif e:tip='首局从零出发。先救人，再逐级挑战。用已赚魔石规划加点，也会留钱等后续高价天赋。'
            else:tip='天赋与科技独立设置。自选装备只改变初始掉落池，开局不会直接穿戴。额外首领按实际开放条件进入。'
            self.launch_alert.set(tip)
        except (ValueError,tk.TclError,KeyError,TypeError,OSError):
            self.start_detail.set('请输入有效的独立档名。');self.talent_resume.set('');self.friend_status.set('');self.launch_alert.set('档名支持英文、数字、短横线和下划线。')
        if hasattr(self,'play'):
            self.play.configure(text='开始成长' if e else '开始逐级挑战' if self.ladder.get() else '开始挑战')
    def edit_gear(self,where):
        row=self.pool_view.selection()
        if not row:return
        name=row[0];target=self.goals if where=='goal' else self.preunlocked
        if name in target:target.remove(name)
        else:
            target.add(name)
            if where=='goal':
                self.gear_policy.set(POLICIES['targets'])
                self.ban.set(','.join(v for v in self.exclusions()if v.lower()!=name.lower()))
            else:self.earned.set(False)
        self.refresh_begin();self.refresh_pool()


    def create_traits(self,p):
        head=panel(p);head.pack(fill='x',padx=19,pady=12)
        label(head,'魔女天赋',FG,14,True).pack(side='left')
        button(head,'全部满级',lambda:self.levels(CAPS)).pack(side='right')
        button(head,'清零',lambda:self.levels([0]*12)).pack(side='right',padx=6)
        self.points_button=button(head,'魔石试算',self.open_point_planner)
        self.points_button.pack(side='right',padx=3)
        button(head,'AI 分配',self.auto_levels).pack(side='right',padx=6)
        entry(head,self.level_budget,4).pack(side='right',ipady=3)
        label(head,'总等级 0–72',MUTED,9).pack(side='right',padx=8)
        grid=panel(p);grid.pack(fill='x',padx=15)
        for k in range(3):
            c=panel(grid,FIELD);c.grid(row=0,column=k,sticky='nsew',padx=4)
            grid.grid_columnconfigure(k,weight=1,uniform='set')
            label(c,TRAITS[4*k].group,MINT,12,True).pack(fill='x',padx=11,pady=(8,3))
            for j in range(4):
                i=4*k+j;q=TRAITS[i];a=panel(c,FIELD);a.pack(fill='x',padx=10,pady=(3,0))
                label(a,q.label,FG,10).pack(side='left');label(a,fg=GOLD,bold=True,textvariable=self.traitVars[i]).pack(side='right')
                bar=tk.Scale(c,from_=0,to=q.maximum,variable=self.traitVars[i],orient='horizontal',bg=FIELD,fg=FG,troughcolor=BG,
                    highlightthickness=0,bd=0,showvalue=0,sliderlength=15,sliderrelief='flat',width=9,activebackground=MINT,cursor='hand2')
                bar.pack(fill='x',padx=9)
                label(c,q.effect,MUTED,8).pack(fill='x',padx=11,pady=(0,6))
        group=panel(p);group.pack(fill='x',padx=19,pady=(11,3))
        check(group,'使用受伤预测模型',self.use_risk).pack(side='left')
        button(group,'出发与收集设置',lambda:self.select('出发设置')).pack(side='left',padx=10)
        line=panel(p);line.pack(fill='x',padx=19,pady=4)
        label(line,'禁止解锁的装备 ID',MUTED,9).pack(side='left',padx=(0,10));entry(line,self.ban).pack(fill='x',expand=True,ipady=4)
        label(p,'可在「永久解锁」按名称勾选排除项。selected 为累积档，verified 为通关档，填新档名可从零开始。',MUTED,9,wraplength=690,justify='left').pack(fill='x',padx=19,pady=6)
    def create_tech(self,p):
        head=panel(p);head.pack(fill='x',padx=20,pady=14)
        label(head,'开局科技',FG,14,True).pack(side='left')
        check(head,'交给 AI',self.autotech,self.update_tech).pack(side='right')
        self.carry_switch=check(head,'沿用此档已通关的科技',self.carry,self.update_tech)
        self.carry_switch.pack(side='right',padx=12)
        self.techHint=tk.StringVar()
        label(p,fg=MUTED,size=10,textvariable=self.techHint,wraplength=690,justify='left').pack(fill='x',padx=20,pady=6)
        g=panel(p);g.pack(fill='x',padx=16,pady=6)
        self.choices=[]
        for i,(_,name,threshold) in enumerate(TECH):
            c=check(g,'%-2d   %s'%(i+1,name),self.techVars[i],self.remember_tech)
            c.grid(row=i%7,column=i//7,sticky='ew',padx=6,pady=5);self.choices.append(c)
            c.bind('<Enter>',lambda e,k=i:self.describe_tech(k))
            c.bind('<Leave>',lambda e:self.techHint.set(self.tech_default))
            c.bind('<FocusIn>',lambda e,k=i:self.describe_tech(k))
            c.bind('<FocusOut>',lambda e:self.techHint.set(self.tech_default))
        for i in range(2):g.grid_columnconfigure(i,weight=1,uniform='tc')
        foot=panel(p);foot.pack(fill='x',padx=18,pady=6)
        button(foot,'开启已解锁',lambda:self.set_tech(True)).pack(side='left')
        button(foot,'全部关闭',lambda:self.set_tech(False)).pack(side='left',padx=8)
        label(p,'默认按首次挑战设置前置进度。勾选沿用后，也可选择本 AI 档已实际通关的等级所开放的科技。',MUTED,9,wraplength=670,justify='left').pack(fill='x',padx=20,pady=(4,0))
    def create_unlocks(self,p):
        self.pool_rows=fetch(ROOT/'研究'/'证据'/'解锁候选.json',{})
        NAMES.update(fetch(ROOT/'研究'/'证据'/'实战名称.json',{}))
        NAMES['DimLightDarkcite']=NAMES['DimLightDarkQuartz']
        NAMES.update({k:v['name'] for k,v in self.pool_rows.items() if v.get('name')})
        self.kinds={}
        for key,value in self.catalog.items():
            k=value['id']
            self.kinds[k]={'Item':'道具','Weapon':'头骨','Quintessence':'精华'}[value['type']]
            NAMES[k]=value['label']
            self.pool_rows.setdefault(k,dict(a='',b='',seen=[],price=[],received=[]))
        extras,_=packs()
        NAMES.update({value['id']:value['label']for value in extras.values()})
        NAMES.update({'Fox':'狐狸','Ogre':'食人魔','Druid':'德鲁伊','DeathKnight':'死亡骑士','WitchFruit':'魔女果实'})
        self.pool_search=tk.StringVar();self.pool_info=tk.StringVar();self.pool_detail=tk.StringVar()
        top=panel(p);top.pack(fill='x',padx=17,pady=(13,5))
        label(top,'永久装备',FG,13,True).pack(side='left')
        button(top,'神话祭坛 · 5 组',self.addons).pack(side='left',padx=(13,0))
        ttk.Combobox(top,textvariable=self.gear_policy,values=list(POLICIES.values()),font=(F,10),state='readonly',width=19).pack(side='right',ipady=2)
        line=panel(p);line.pack(fill='x',padx=17,pady=(5,8))
        label(line,'筛选名称、ID 或铭刻',MUTED,9).pack(side='left',padx=(0,10))
        entry(line,self.pool_search,14).pack(side='left',fill='x',expand=True,ipady=4)
        button(line,'清空筛选',lambda:self.pool_search.set('')).pack(side='right',padx=(8,0))
        label(p,fg=GOLD,size=9,textvariable=self.pool_info).pack(fill='x',padx=17,pady=(0,6))
        pad=panel(p);pad.pack(fill='both',expand=True,padx=17)
        view=ttk.Treeview(pad,columns=('state','title','keys','cost','delta'),height=7,selectmode='browse',show='headings')
        self.pool_view=view
        for col,label_text,size in [('state','本档',93),('title','装备',121),('keys','铭刻组合',164),('cost','历史价格',92),('delta','保守估值',76)]:
            view.heading(col,text=label_text);view.column(col,width=size,minwidth=55,anchor='w')
        view.tag_configure('own',foreground=MINT);view.tag_configure('blocked',foreground=HOT)
        bar=ttk.Scrollbar(pad,orient='vertical',command=view.yview)
        view.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y');view.pack(side='left',fill='both',expand=True)
        foot=panel(p);foot.pack(fill='x',padx=17,pady=6)
        self.pool_button=button(foot,'禁止解锁所选装备',self.toggle_pool)
        self.pool_button.pack(side='left')
        self.goal_button=button(foot,'加入目标清单',lambda:self.edit_gear('goal'));self.goal_button.pack(side='left',padx=6)
        self.initial_button=button(foot,'加入初始池',lambda:self.edit_gear('initial'));self.initial_button.pack(side='left')
        button(foot,'清空两份清单',self.clear_plans).pack(side='right')
        label(p,fg=FG,size=9,textvariable=self.pool_detail,wraplength=626,justify='left').pack(fill='x',padx=17,pady=(2,6))
        label(p,'长期估值只比较未来掉落。结账时还要核对当局配装、实际报价和余额。',MUTED,9,wraplength=630,justify='left').pack(fill='x',padx=17,pady=(0,6))
        view.bind('<<TreeviewSelect>>',self.pool_details)
        self.pool_search.trace_add('write',self.refresh_pool)
        self.profile.trace_add('write',self.refresh_pool)
        self.ban.trace_add('write',self.refresh_pool)
        self.refresh_pool()
    def clear_plans(self):
        self.goals.clear();self.preunlocked.clear();self.refresh_pool();self.refresh_begin()
    def exclusions(self):
        return [q.strip() for q in re.split(r'[,，;； ]+',self.ban.get()) if q.strip()]
    def refresh_pool(self,*_):
        try:wallet=read_wallet(self.profile.get())
        except (ValueError,OSError):wallet={}
        self.pool_cash=wallet.get('darkQuartz',0)
        self.owned={k.partition('|')[2] for k in wallet.get('unlocked',[])}
        omitted={q.lower() for q in self.exclusions()}
        needle=self.pool_search.get().lower().strip()
        view=self.pool_view
        old=view.selection()
        view.delete(*view.get_children())
        for k,v in sorted(self.pool_rows.items(),key=lambda kv:(kv[0] not in self.owned,kv[0].lower() not in omitted,cn(kv[0]))):
            glyphs={2:'随机同名 × 2',1:'随机两种'}.get(v.get('roll'),cn(v['a'])+' · '+cn(v['b']))
            if not v['a'] and not v['b']:glyphs=self.kinds.get(k,'道具')+' · 待观察'
            words=[word for words in v.get('variants',[]) for word in words.split('|')]
            if needle not in ' '.join([k,cn(k),self.kinds.get(k,''),glyphs,v['a'],v['b'],*words,*map(cn,words)]).lower():continue
            prices=v['price'];cost='待观察' if not prices else str(prices[0]) if len(prices)==1 else str(min(prices))+'–'+str(max(prices))
            text='已解锁' if k in self.owned else '已禁止' if k.lower() in omitted or '*' in omitted else 'AI 评估' if self.curated.get() else '已暂停'
            if k not in self.owned and text!='已禁止':
                if k in self.preunlocked:text='初始池'
                elif self.gear_code()=='targets':text='收集目标'if k in self.goals else '清单外'
                elif self.gear_code()=='collect':text='可收集'
            forecast=v.get('projection')
            if text=='AI 评估' and forecast:
                permitted=forecast['approved']
                if forecast['n']<12:text='样本不足'
                elif not permitted:text='暂缓'
                elif self.pool_cash<min(permitted)+20:text='先留魔石'
                else:text='值得比较' if len(permitted)==len(prices) else '看报价'
            tag='own' if text=='已解锁' else 'blocked' if text=='已禁止' else 'candidate'
            score=forecast or v.get('latest') or {}
            val=format(score['adjusted'],'+.1f') if score and score.get('n',20)>=12 else '—'
            view.insert('','end',iid=k,values=(text,cn(k),glyphs,cost,val),tags=(tag,))
        visible=view.get_children()
        self.pool_info.set(f'显示 {len(visible)}/{len(self.pool_rows)}     商人已购 {len(self.owned&set(self.kinds))}     初始池 {len(self.preunlocked)}     目标 {len(self.goals)}     排除 {len(omitted)}')
        if visible:
            choice=old[0] if old and old[0] in visible else visible[0]
            view.selection_set(choice);view.see(choice)
        self.pool_details()
    def pool_details(self,*_):
        choice=self.pool_view.selection()
        if not choice:
            self.goal_button.configure(state='disabled');self.initial_button.configure(state='disabled')
            self.pool_detail.set('没有匹配的装备。');self.pool_button.configure(state='disabled');return
        k=choice[0];row=self.pool_rows[k];score=row.get('latest')
        deny={q.lower() for q in self.exclusions()}
        self.goal_button.configure(text='移出目标清单' if k in self.goals else '加入目标清单',state='normal' if k in self.kinds else 'disabled')
        try:blank=empty(read_wallet(self.profile.get()))
        except (ValueError,OSError):blank=False
        self.initial_button.configure(text='移出初始池' if k in self.preunlocked else '加入初始池',
            state='normal' if k in self.kinds and (k in self.preunlocked or blank and not self.earned.get() and not self.ladder.get()) else 'disabled')
        action='取消禁止' if k.lower() in deny else '禁止解锁所选装备'
        self.pool_button.configure(text=action,state='normal' if k not in self.owned and '*' not in deny else 'disabled')
        text=self.kinds.get(k,'装备')+'    '+cn(k)+'  /  '+k+'    ·    出现于 '+str(len(row['seen']))+' 局'
        forecast=row.get('projection')
        if forecast:
            accepted=forecast['approved']
            if forecast['n']<12:
                detail='可比装备或配装不足，等待更多记录。'
            else:
                detail=f"{forecast['n']} 套配装中 {forecast['positive']:.0%} 的估计增益为正。"
                if accepted:
                    detail+='可考虑 '+ '、'.join(str(p) for p in accepted)+' 魔石的报价。'
                else:detail+='历史报价均未通过长期筛选。'
            if row.get('roll'):text+='    ·    按多种可能铭刻计分'
            if row.get('retained',1)<1:text+=f"    ·    持续消耗阈值 {row['retained']:.0%}"
            text+='\n'+detail
        elif score:
            text+=f"\n最近估值取自 {score['run']}，对照 {score['samples']} 套历史配装，其中 {score['positive']:.0%} 的估计增益为正。"
        if row['received']:
            tag,frame,fee=row['received'][0]
            text+=f"\n{tag} 在第 {frame:,} 帧选择解锁，实际档案新增这件装备，报价 {fee:,} 魔石。"
        self.pool_detail.set(text)
    def toggle_pool(self):
        selected=self.pool_view.selection()
        if not selected or selected[0] in self.owned:return
        k=selected[0];items=self.exclusions()
        if '*' in items:return
        self.ban.set(','.join([q for q in items if q.lower()!=k.lower()] if k.lower() in {q.lower() for q in items} else items+[k]))
    def create_journey(self,p):
        top=panel(p);top.pack(fill='x',padx=18,pady=(13,8))
        label(top,'逐级挑战',MINT,14,True).pack(side='left')
        check(top,'本次按通关进度递进',self.ladder,self.ladder_changed).pack(side='right')
        self.route_text=tk.StringVar();self.route_progress=tk.StringVar()
        label(p,fg=GOLD,size=10,textvariable=self.route_text,wraplength=610,justify='left').pack(fill='x',padx=18,pady=(2,9))
        board=panel(p);board.pack(fill='x',padx=15)
        self.step_tiles=[]
        for i,stage in enumerate(CHOICES):
            tile=panel(board,FIELD);tile.grid(row=i//4,column=i%4,padx=4,pady=4,sticky='nsew')
            label(tile,stage,FG,10,True).pack(fill='x',padx=9,pady=(6,0))
            detail=label(tile,'待挑战',MUTED,9)
            detail.pack(fill='x',padx=9,pady=(0,7));self.step_tiles.append(detail)
        for i in range(4):board.grid_columnconfigure(i,weight=1,uniform='ladder')
        label(p,fg=FG,size=10,textvariable=self.route_progress,wraplength=610,justify='left').pack(fill='x',padx=18,pady=(7,0))
        label(p,'从普通模式开始，每次核验胜利后才进入下一关。失败保留在原难度。左侧挑战难度为本次终点，局数为最多尝试次数，达标提前结束。',MUTED,9,wraplength=610,justify='left').pack(fill='x',padx=18,pady=(10,4))
        label(p,'使用同一 AI 档案继续，只有逐级挑战取得的成绩会点亮上方进度。科技按前一级开放，手动方案按难度应用。需要新开局时请用新的档案名。',MUTED,9,wraplength=610,justify='left').pack(fill='x',padx=18,pady=(4,9))
        self.profile.trace_add('write',self.refresh_journey)
        self.mode.trace_add('write',self.refresh_journey)
        self.count.trace_add('write',self.refresh_journey)
        self.refresh_journey()
    def refresh_journey(self,*_):
        try:
            name=self.profile.get()
            rows=load_run(name)['steps'];at=level(rows);target=self.difficulty()
        except (ValueError,KeyError,OSError):
            self.route_text.set('请检查档案名和已保存的逐级记录。');self.route_progress.set('')
            for cell in self.step_tiles:cell.configure(text='—',fg=MUTED)
            return
        cnt=collections.Counter(s['difficulty'] for s in rows)
        self.route_text.set(f'档案 {name}    ·    已过 {at+1} / 12    ·    本次终点 {CHOICES[target+1]}')
        for i,cell in enumerate(self.step_tiles):
            k=i-1
            if k<at:cell.configure(text=f'通过 · {cnt[k]} 局',fg=MINT)
            elif k==at and k<=target:cell.configure(text=f'下一关 · 已试 {cnt[k]} 局',fg=GOLD)
            else:cell.configure(text='待挑战' if k<=target else '本次范围外',fg=MUTED)
        if at>target:msg='本档已在逐级挑战中通过当前目标。'
        else:msg=f'下次从{CHOICES[at+1]}出发，本次最多尝试 {self.count.get() or "—"} 局。'
        self.route_progress.set(msg+' 累计记录 '+str(len(rows))+' 局。')
    def ladder_changed(self):
        if self.ladder.get():self.earned.set(False);self.preunlocked.clear()
        self.play.configure(text='开始逐级挑战' if self.ladder.get() else '开始挑战')
        self.carry_switch.configure(state='disabled' if self.ladder.get() or self.earned.get() else 'normal')
        self.update_tech();self.refresh_journey();self.refresh_begin()
    def create_live(self,p):
        self.heading=tk.StringVar(value='等待游戏启动');self.info=tk.StringVar();self.bag=tk.StringVar();self.link=tk.StringVar()
        row=panel(p);row.pack(fill='x',padx=17,pady=(7,3))
        self.live_details=button(row,'决策明细',lambda:self.open_decisions(True));self.live_details.pack(side='right')
        label(row,fg=MINT,size=12,bold=True,textvariable=self.heading,justify='left',wraplength=520).pack(side='left',fill='x',expand=True)
        label(p,fg=FG,size=10,textvariable=self.info,wraplength=630,justify='left').pack(fill='x',padx=17,pady=(2,5))
        self.board=tk.Canvas(p,bg=BG,height=152,highlightthickness=0)
        self.board.pack(fill='both',expand=True,padx=17,pady=(5,7))
        label(p,fg=FG,size=9,textvariable=self.bag,wraplength=630,justify='left').pack(fill='x',padx=17,pady=(0,8))
        self.decisions=ttk.Treeview(p,columns=('action','effect','price','scope'),show='headings',height=4,selectmode='browse')
        for col,name,width in (('action','候选动作',202),('effect','策略分',74),('price','标价',95),('scope','判断依据',188)):
            self.decisions.heading(col,text=name);self.decisions.column(col,width=width,anchor='w')
        self.decisions.pack(fill='x',padx=17)
        self.decisions.bind('<Double-1>',lambda e:self.open_decisions(True))
        label(p,fg=GOLD,size=9,textvariable=self.link,wraplength=630,justify='left').pack(fill='x',padx=17,pady=(8,11))
    def create_history(self,p):
        h=panel(p);h.pack(fill='x',padx=18,pady=12)
        label(h,'本机实战记录',FG,13,True).pack(side='left')
        button(h,'成长战报',self.open_story).pack(side='left',padx=8)
        button(h,'刷新',self.history).pack(side='right')
        button(h,'核验证据',self.proof_desk).pack(side='right',padx=8)
        button(h,'实战研究台',self.research).pack(side='right')
        a=panel(p);a.pack(fill='both',expand=True,padx=18)
        self.table=ttk.Treeview(a,columns=('trial','diff','result','level','kills','time'),show='headings',selectmode='browse')
        scroll=ttk.Scrollbar(a,orient='vertical',command=self.table.yview);self.table.configure(yscrollcommand=scroll.set)
        for k,name,width in [('trial','试次',153),('diff','难度',72),('result','结局',80),('level','进度',90),('kills','击杀',58),('time','耗时',64)]:
            self.table.heading(k,text=name);self.table.column(k,width=width,anchor='w')
        self.table.pack(side='left',fill='both',expand=True);scroll.pack(side='right',fill='y')
        self.table.bind('<Double-1>',lambda e:self.inspect())
        controls=panel(p);controls.pack(fill='x',padx=18,pady=14)
        self.history_details=button(controls,'决策明细',self.open_decisions,True);self.history_details.pack(side='left')
        button(controls,'查看末帧',self.inspect).pack(side='left',padx=(7,0))
        button(controls,'打开证据目录',self.open_run).pack(side='left',padx=8)
        button(controls,'跟踪当前实战',self.follow_live).pack(side='right')
    def levels(self,values):
        for v,n in zip(self.traitVars,values,strict=True):v.set(n)
    def select(self,name):
        for k,p in self.pages.items():
            p.pack_forget();self.tabs[k].config(bg=MINT if k==name else FIELD,fg=BG if k==name else FG)
        self.pages[name].pack(fill='both',expand=True)
        if name=='历史复盘':self.history()
        if name=='出发设置':self.refresh_begin()
        if name=='永久解锁':self.refresh_pool()
        if name=='逐级挑战':self.refresh_journey()
        if name=='实战观察':self.shown=None
    def selected_style(self):
        return next((key for key,value in STYLES.items() if value==self.style.get()),'auto')
    def difficulty(self):return CHOICES.index(self.mode.get())-1
    def prior_level(self):
        dm=self.difficulty()
        if self.earned.get() or self.ladder.get() or not self.carry.get() or dm<0:return dm-1
        try:return eligible(dm,read_wallet(self.profile.get()),True)
        except (ValueError,OSError):return dm-1
    def update_tech(self,*_):
        dm=self.difficulty();auto=self.autotech.get();prior=self.prior_level();pool=allowed(dm,prior)
        stored=self.savedTech.get(str(dm),pool)
        use=choose_tech('auto',dm,self.selected_style(),prior) if auto else pool&stored
        for i,c in enumerate(self.choices):
            on=bool(pool&(1<<i))
            c['state']='normal' if on and not auto else 'disabled'
            self.techVars[i].set(bool(use&(1<<i)))
        self.tech_default=('普通模式不使用魔镜科技。' if dm<0 else f'已选 {use.bit_count()} / {pool.bit_count()} 项。悬停查看用途，取消「交给 AI」可单独保存。')
        self.techHint.set(self.tech_default);self.refresh_begin()
    def describe_tech(self,index):
        notes=('规划初始双头骨','选择开局装备','开放预兆宝箱的可能','在黑市增加特殊商品','增加黑暗技能候选','花骨粉强化属性','用魔石重抽黑市道具','给配装补足刻印','继续扩大黑暗技能选择','提高骨墓的骨粉收益','增加金币堆收益','增加诅咒类技能候选','开放城堡中的观测仪')
        key,title,required=TECH[index]
        if self.difficulty()<0:
            self.techHint.set('普通模式不使用魔镜科技。');return
        label='未开放' if self.prior_level()<required else ('已选' if self.techVars[index].get() else '未选')
        self.techHint.set(f'{label} · 通关魔镜 {required} 后可用 · {notes[index]}')
    def remember_tech(self):
        self.savedTech[str(self.difficulty())]=sum(1<<i for i,v in enumerate(self.techVars) if v.get())
        self.update_tech()
    def set_tech(self,all_on):
        self.autotech.set(False);self.savedTech[str(self.difficulty())]=allowed(self.difficulty(),self.prior_level()) if all_on else 0;self.update_tech()
    def show_wallet(self,*_):
        if hasattr(self,'choices'):self.update_tech()
        name=self.profile.get()
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,70}',name):
            self.wallet.set('档名用英文字母、数字、- 或 _');return
        try:d=read_wallet(name)
        except (ValueError,OSError):
            self.wallet.set('AI 档案无法读取');return
        wins=completed(d)
        best=max(wins,default=-2)
        award='' if best< -1 else '    ·    已过普通' if best<0 else '    ·    已过镜 '+str(best)
        self.refresh_begin()
        self.wallet.set('魔石 {:,}    ·    解锁 {} 件'.format(d.get('darkQuartz',0),len(d.get('unlocked',[])))+award)
    def open_point_planner(self):
        from pointdesk import TalentDesk
        try:
            self.point_window=TalentDesk(self)
            return self.point_window
        except (ValueError,OSError,KeyError,tk.TclError) as exc:
            messagebox.showerror('天赋试算不可用',str(exc),parent=self.root)
    def auto_levels(self):
        try:
            budget=int(self.level_budget.get())
            self.levels(talents('auto',self.selected_style(),budget))
        except (TypeError,ValueError):
            messagebox.showerror('无法分配','总等级请输入 0 至 72 的整数。',parent=self.root)
    def save(self):
        cfg=dict(level_budget=self.level_budget.get(),mode=self.mode.get(),ai_tech=self.autotech.get(),earned_tech=self.carry.get(),style=self.style.get(),display=self.display.get(),profile=self.profile.get(),technology=self.savedTech,
                 earned_mode=self.earned.get(),witch_limit=self.witch_limit.get(),dark=self.choose_dark.get(),emperor=self.choose_emperor.get(),
                 collection_policy=self.gear_code(),planned_gear=sorted(self.goals),starting_pool=sorted(self.preunlocked),
                 traits=[n.get() for n in self.traitVars],curated=self.curated.get(),ban=self.ban.get(),risk=self.use_risk.get())
        WORK.mkdir(exist_ok=True,parents=True)
        self.settings.write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf8')
    def args(self,name):
        dm=self.difficulty();seed=self.seed.get().strip();count=int(self.count.get())
        if count<1 or count>100:raise ValueError('局数必须在 1 至 100 之间。')
        if not re.fullmatch('[a-zA-Z0-9_-]{1,70}',self.profile.get()):raise ValueError('请使用英文字母、数字、- 或 _ 作为档名。')
        mask=sum(1<<i for i,v in enumerate(self.techVars) if v.get())
        command=['--kind','play','--name',name,'--mode','normal' if dm<0 else 'dm'+str(dm),'--traits',json.dumps([v.get() for v in self.traitVars]),
            '--profile',self.profile.get(),'--history','profile' if self.carry.get() else 'first','--tech','auto' if self.autotech.get() else str(mask),'--unlocks',self.gear_code(),'--exclude',','.join(self.exclusions()),
            '--style',self.selected_style(),'--risk','on' if self.use_risk.get() else 'off','--count',str(count)]
        wallet=read_wallet(self.profile.get())
        if self.gear_code()=='targets':
            if {x.casefold()for x in self.goals}&{x.casefold()for x in self.exclusions()}:raise ValueError('同一件装备既被列为目标又被排除，请调整清单。')
            if not self.goals:raise ValueError('请在永久解锁页指定至少一件目标装备')
            command.extend(['--goals',','.join(sorted(self.goals))])
        if self.earned.get():
            if not empty(wallet) and 'development' not in wallet:raise ValueError('从零成长需要新档名，或继续已有的实赚成长档')
            command.extend(['--progression','earned'])
            if self.witch_limit.get().strip():
                v=int(self.witch_limit.get())
                if v<0:raise ValueError('加点限额不能为负数')
                command.extend(['--witch-cap',str(v)])
            opening(wallet,'earned',[v.get()for v in self.traitVars],min(dm,cleared_prefix(wallet)),self.selected_style())
        else:
            if 'development' in wallet:raise ValueError('本档已有实赚成长记录，请打开从零成长选项')
            if empty(wallet) and self.preunlocked:command.extend(['--initial-gear',','.join(sorted(self.preunlocked))])
        if self.ladder.get() and self.mission()!='mirror':raise ValueError('额外首领请在自由开局或从零成长中选择。')
        command.extend(['--ending',self.mission(),'--limit','1450000'])
        if seed:
            if not -(2**31)<=int(seed)<2**31:raise ValueError('种子应为 32 位有符号整数。')
            command.extend(['--seed',str(int(seed))])
        if self.display.get().startswith('窗口'):command.extend(['--window','--sample','60'])
        if self.earned.get():
            command.extend(['--phase-tech',json.dumps({} if self.autotech.get() else self.savedTech,separators=(',',':'))])
        elif self.ladder.get():
            if level(load_run(self.profile.get())['steps'])>dm:raise ValueError('已完成这个目标。可以提高目标、切换档案或关闭逐级挑战。')
            table={} if self.autotech.get() else self.savedTech
            command.extend(['--phase-tech',json.dumps(table,separators=(',',':'))])
        return command
    def native(self):
        if self.proc is not None:
            self.notice.set('等待已开始的挑战结算后，再接管独立存档。');return
        if self.native_desk is not None:
            self.native_desk.window.deiconify();self.native_desk.window.lift();return
        from campaign_desk import CampaignDesk
        self.native_desk=CampaignDesk(self)
    def start(self):
        try:
            if self.native_desk and self.native_desk.proc is not None:return
            if self.proc is not None:return
            if running():raise ValueError('检测到已有小骨进程。AI 没有接管该游戏。')
            name=time.strftime('play-%Y%m%d-%H%M%S');opts=self.args(name)
            self.save()
            if not (SOURCE/'Skul.exe').is_file():raise ValueError('游戏位置无效。请通过 SKUL_SOURCE 指向本机小骨安装目录。')
            self.own=name;self.follow=True;self.current=None
            if (WORK/'STOP').exists():raise ValueError('当前工作区有全局停止标记。请先检查其他运行。')
            self.log=(WORK/(name+'.log')).open('wb')
            exe=Path(sys.executable).with_name('python.exe')
            driver='expedition.py' if self.earned.get() else 'journey.py' if self.ladder.get() else 'run.py'
            self.proc=subprocess.Popen([str(exe),'-B','-u',str(ROOT/driver),*opts],cwd=ROOT,env=dict(os.environ,PYTHONUTF8='1'),
                stdout=self.log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self.play['state']='disabled';self.stop['state']='normal';self.status.set('正在核验并启动');self.notice.set('首次启动将核对本地副本。只运行一个客户端。')
            self.select('实战观察')
        except Exception as e:messagebox.showerror('未启动',str(e),parent=self.root)
    def request_stop(self):
        if self.own and self.proc is not None:
            (WORK/(self.own+'.stop')).touch();self.notice.set('已发出停止请求，正在等待游戏退出和存档复核。');self.stop['state']='disabled'
    def tick(self):
        try:
            if self.proc is not None:
                code=self.proc.poll()
                if self.follow and self.own:
                    candidates=list((WORK/'runs').glob(self.own+'*'))
                    if candidates:self.current=max(candidates,key=lambda p:p.name)
                if code is not None:
                    self.log.close();self.log=None;self.proc=None;self.play['state']='normal';self.stop['state']='disabled'
                    self.status.set('运行结束' if not code else '运行异常')
                    self.show_wallet();self.refresh_pool();self.refresh_journey();self.refresh_begin()
                    if code:
                        lines=(WORK/(self.own+'.log')).read_text(encoding='utf8',errors='replace').splitlines()
                        messagebox.showerror('运行异常',('\n'.join(lines[-5:]))[-640:],parent=self.root)
            if self.proc is not None and self.pages['逐级挑战'].winfo_ismapped():self.refresh_journey()
            if self.current and self.pages['实战观察'].winfo_ismapped():self.draw(self.current)
        except Exception as exc:self.notice.set(str(exc)[:115])
        finally:self.root.after(480,self.tick)
    def proof_desk(self):
        from proofdesk import ProofDesk
        if hasattr(self,'checker') and self.checker.top.winfo_exists():
            self.checker.top.deiconify();self.checker.top.lift();return
        self.checker=ProofDesk(self.root)
    def research(self):
        for root in (ROOT.parent,ROOT):
            report=root/'实战研究台.html'
            if report.is_file():
                os.startfile(report);return
        messagebox.showinfo('实战研究台','请把随包的实战研究台.html 放到 SkulPilot 文件夹内或同级目录，也可以直接用浏览器打开。',parent=self.root)
    def open_story(self):
        for path in (ROOT.parent/'成长实战/战报.html',ROOT/'成长实战/战报.html',ROOT/'战报.html'):
            if path.is_file():os.startfile(path);return
        messagebox.showinfo('成长战报','请在程序目录旁放置「成长实战」文件夹，或将战报.html 放进程序目录。此处打开的是已归档的实验报告。',parent=self.root)
    def history(self):
        self.table.delete(*self.table.get_children())
        paths=sorted((WORK/'runs').glob('*/result.json'),key=lambda p:p.stat().st_mtime,reverse=True)
        for path in paths:
            row=fetch(path,{})
            state=row.get('last') or {};dm=row.get('request',{}).get('difficulty',-1)
            status='通过核验' if row.get('cleared') else STATUS.get(row.get('status'),row.get('status',''))
            if row.get('status')=='dark_goal'and row.get('goal_met'):status='隐藏通过'
            if row.get('ending','mirror')!='mirror'and row.get('cleared'):status='目标达成' if row.get('goal_met')else'本体通过'
            if row.get('audited') is False:status='流程异常'
            if row.get('practice'):status='练习 · '+status
            ch=state.get('chapter','').replace('Hardmode','').replace('Chapter','第') or '—'
            val=[path.parent.name,'普通' if dm<0 else '魔镜 '+str(dm),status,ch+' · '+str(state.get('room','—')),state.get('kills',0),f"{row.get('seconds',0)/60:.1f} 分"]
            self.table.insert('','end',iid=path.parent.name,values=val)
    def open_run(self):
        if self.table.selection():os.startfile(str(WORK/'runs'/self.table.selection()[0]))
    def open_decisions(self,live=False):
        from decisiondesk import DecisionDesk
        directory=self.current if live else (WORK/'runs'/self.table.selection()[0] if self.table.selection() else None)
        if directory is None:
            self.status.set('请先选择一局记录。' if not live else '暂无可查看的实战。')
            return
        if not (directory/'decisions.jsonl').is_file():
            self.status.set('本局还没有可查看的决策。')
            return
        self.detail_window=DecisionDesk(self.root,directory,cn,caption,live)
        return self.detail_window
    def inspect(self):
        if not self.table.selection():return
        self.follow=False;self.current=WORK/'runs'/self.table.selection()[0];self.select('实战观察')
    def follow_live(self):
        self.follow=True
        if self.own:
            c=list((WORK/'runs').glob(self.own+'*'))
            if c:self.current=max(c,key=lambda p:p.name)
        self.select('实战观察')
    def draw(self,directory):
        s=fetch(directory/'latest.json')
        if not s:return
        result=fetch(directory/'result.json',{})
        b=self.board
        key=(directory.name,s['frame'],bool(result),b.winfo_width(),b.winfo_height())
        if self.shown==key:return
        self.shown=key
        name='普通' if s['difficulty']<0 else '魔镜 '+str(s['difficulty'])
        ch=s['chapter'].replace('Hardmode','').replace('Chapter','第').replace('Castle','城堡')
        if ch.startswith('第'):ch+='章'
        self.heading.set(f"{name}  /  {ch}  ·  场景 {s['room']}    {cn(s['skull'])} + {cn(s['nextSkull'])}")
        self.info.set(f"生命 {s['hp']:.0f} / {s['maxHp']:.0f}   护盾 {s['shield']:.0f}    金币 {s['gold']}    骨粉 {s['bones']}    魔石 {s['darkQuartz']}    击杀 {s['kills']}    帧 {s['frame']:,}")
        self.bag.set('装备  '+('   /   '.join(map(cn,s['items'])) or '暂无')+'     精华  '+cn(s['essence']))
        if self.proc is not None and self.follow:self.status.set('AI 运行中    ·    '+directory.name)
        self.decisions.delete(*self.decisions.get_children())
        dec=last_json(directory/'decisions.jsonl')
        trans={'opening estimate':'开局观测与配装','combined item value':'比较两件组合','equipment delta':'整套收益','reserve food':'预留回血费','healing':'补血','fund awakening':'保留觉醒资源','insufficient':'余额不足','protect future pool':'保护掉落池','reach inscription breakpoint':'补足铭刻','compare skull pairs':'比较头骨搭配','pair completes set':'两件联购','route':'路线选择','long horizon':'长期掉落收益','player exclusion':'已排除','defer: sparse evidence':'证据不足，暂缓','quintessence':'精华收益','save funds':'留钱','main skull evolution':'强化主力','potion':'药水'}
        trans.update({'joint equipment and inscription':'换装和铭刻联合计算','joint shelf allocation':'同时比较多件装备','value of new shelf':'刷新预期收益','conditional inscription draw':'指定铭刻的期望收益','optional service':'野外服务收益','spare fragments':'分配多余骨粉','preserve next awakening':'预留觉醒成本','allocate fragments to both skulls':'比较双方觉醒顺序','planned allocation':'预算内最优组合','defer level':'延后升级','keep run intact':'保留现有配装'})
        trans.update({'temporary exchange':'试换后取回','planned collection':'计划收集','outside collection plan':'清单外','restore after unlock':'恢复配装','reserve progression':'留钱成长','compare complete bundle':'整组估算','wait for better terms':'等待时机','earned castle ally':'伙伴赠送'})
        for r in dec.get('bids',[])[:8]:
            price=str(r['price'])+{'Gold':' 金','Bone':' 骨','DarkQuartz':' 魔石','HeartQuartz':' 心脏'}.get(monetary_unit(r),'') if r['price'] else '—'
            reason=r.get('reason','')
            name=caption(r['action'])
            if r.get('currency')=='DarkQuartz' and r.get('offer','').startswith('Item|') and r['value']<0:
                name='暂缓 · '+cn(r['offer'].split('|')[1])
            self.decisions.insert('','end',values=(name,round(r['value']-r.get('travel',0),1),price,trans.get(reason,reason)))
        choice=dec.get('chosen','').split(' ',1)
        action=s.get('why','')
        explanations={'ranged':'远程输出','attack':'攻击','hunt':'接近目标','attack through floor':'隔层攻击','climb':'寻找落脚点','switch':'交替头骨','ride':'平台移动','cast':'释放技能','jump':'跳跃','evade':'躲避','anticipate':'预判闪避','evade forecast':'避开预判轨迹','return':'返回','counter':'反击回血','recover':'转化灰血','time next dodge':'等待多段攻击间隙','evade learned rhythm':'按预警闪避','dialog':'推进对话','commit':'完成当前动作','search':'寻找目标','approach':'接近位置','gate':'选择出口','use':'交互','loading':'载入关卡','dismantle':'分解','resist inward motion':'抵消吸力','vertical':'纵向接近','clear long attack':'离开持续伤害区','step':'踏上目标','face':'调整朝向','protect':'保护','wait':'等待','change for clearance':'切换体型通过低顶通道'}
        explanations.update({'resist predicted drift':'抵消持续牵引','burst against drift':'冲刺摆脱牵引','change during drift':'切换头骨躲避','shelter from drift':'使用精华躲避','time next dodge':'预留冲刺时机','dash through volley':'穿过多段攻击','wait between strikes':'等待连击间隙','step outside volley':'离开连击范围','attack exposed edge':'攻击场边目标','protect outside field':'保护落点','evade':'闪避','hold outside long attack':'远离持续攻击'})
        explanations.update({'protect exposed action':'回避高风险动作','watch expansion':'检查神话祭坛','check contact':'核对命中','probe vertical reach':'试探垂直距离','hold':'维持操作','line up open column':'选择无遮挡起跳点','dark objective confirmed':'隐藏目标已确认','break barrier for release':'打破囚笼','probe alternate weapon':'尝试备用头骨'})
        action=explanations.get(action,explanations.get(action.split(' ')[0],action))
        self.link.set('最近选择  '+(caption(choice[1]) if len(choice)>1 else '—')+'     动作  '+action+'     风险推理  '+format(s.get('riskChecks',0),','))
        if not result and self.proc is not None and self.follow:
            parts=['已救 '+str(int(s.get('rescued')or 0).bit_count())+'/4','永久装备 '+str(len(s.get('unlocked')or []))]
            if s.get('difficulty',-1)>=0:parts+=['线索 '+str(int(s.get('clues')or 0).bit_count())+'/6']
            if s.get('hiddenClear',-1)>=0:parts+=['黑暗小骨已击败']
            if s.get('emperorCleared'):parts+=['皇帝已击败']
            self.notice.set('    ·    '.join(parts))
        if result:
            saf=result.get('safety',{})
            safe=all(saf.get(n) for n in ['game_exited','removed','save_unchanged'])
            self.notice.set(directory.name+'   ·   '+('隐藏首领已通过' if result.get('status')=='dark_goal' and result.get('goal_met') else '本体通过，额外路线未完成' if result.get('cleared')and result.get('ending','mirror')!='mirror'and not result.get('goal_met')else '通关核验通过' if result.get('cleared') else STATUS.get(result.get('status'),'未计分'))+'   ·   '+('正式存档一致，隔离组件已清理' if safe else '请检查退出记录'))
        self.render_map(s)
    def render_map(self,s):
        b=self.board;b.delete('all');w=b.winfo_width();h=b.winfo_height()
        px=s['footX'];py=s['footY'];sx=s['x'];sy=s['y'];scale=min((w-22)/37,(h-28)/18)
        def xy(x,y):return (w/2+(x-px)*scale,h*.59-(y-py)*scale)
        def spot(x,y,col,r):
            X,Y=xy(x,y);b.create_oval(X-r,Y-r,X+r,Y+r,fill=col,outline='')
        for k in range(-30,31,3):
            x,_=xy(math.floor(px)+k,py);b.create_line(x,0,x,h,fill='#192434')
            _,y=xy(px,math.floor(py)+k);b.create_line(0,y,w,y,fill='#192434')
        v=s.get('segments') or []
        if v:self.map_cache=(s['room'],s['map'],v)
        if getattr(self,'map_cache',None) and self.map_cache[:2]==(s['room'],s['map']):v=self.map_cache[2]
        for j in range(0,len(v),4):
            if v[j+3] in (1,2):b.create_line(*xy(v[j],v[j+2]),*xy(v[j+1],v[j+2]),fill='#778da6' if v[j+3]==1 else '#485c75',width=3)
        v=s['objects']
        for j in range(0,len(v),6):
            if v[j+3]:spot(sx+v[j],sy+v[j+1],GOLD,5 if v[j+5] else 3)
        v=s['enemies']
        for j in range(0,len(v),13):
            if v[j+4]>0 and v[j+7] not in (5,7):spot(sx+v[j],sy+v[j+1],HOT,6 if v[j+7]==3 else 3.7)
        v=s['projectiles']
        for j in range(0,len(v),6):spot(sx+v[j],sy+v[j+1],'#bb99f7',2)
        spot(px,py,MINT,6);x,y=xy(px,py);b.create_line(x,y,x+13*s['facing'],y,fill=MINT,arrow='last',width=2)
        b.create_text(10,9,text='位置示意    青 · 自身    红 · 敌人    黄 · 交互    紫 · 弹道',anchor='nw',fill=MUTED,font=(F,8))
    def quit(self):
        if self.native_desk and self.native_desk.proc is not None:
            self.native_desk.close();self.root.after(600,self.wait_native);return
        if self.proc is not None:
            if messagebox.askyesno('安全退出','停止本次挑战，等待存档检查结束再关闭窗口？',parent=self.root):
                self.request_stop();self.root.after(550,self.wait_close)
            return
        self.save();self.root.destroy()
    def wait_native(self):
        if not self.native_desk or self.native_desk.proc is None:self.quit()
        else:self.root.after(600,self.wait_native)
    def wait_close(self):
        if self.proc is None:self.quit()
        else:self.root.after(500,self.wait_close)
if __name__=='__main__':
    if os.name=='nt':ctypes.windll.user32.SetProcessDPIAware()
    root=tk.Tk();app=App(root);root.mainloop()
