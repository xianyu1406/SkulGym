"""Independent native-save launcher. No mouse automation and no write to the chosen source."""
from __future__ import annotations
from dataclasses import asdict
from pathlib import Path
import ctypes,json,os,secrets,subprocess,sys,time
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pilot.mission import Goal,World,plan,InconsistentGoal
from pilot.autoplay import preferences
from pilot.options import STYLES,TECH
from pilot.config import CAPS,TRAITS
from pilot.career import roster,packs
from pilot.client import running
from pilot.sandbox import ROOT,WORK,SOURCE
from desktop import BG,PANEL,FIELD,FG,MUTED,GOLD,MINT,HOT,BORDER,F,button,panel,field,entry,check,label,CHOICES,POLICIES,fetch
ONE='指定单局';MANY='多局推进';NO_LEVEL='不设通关层数'
AIMS={'balanced':'均衡','time':'效率优先','survival':'优先存活','collection':'收集优先'}
INVEST=['自主升级','保持现有天赋','零天赋上限','自定逐项上限']
DEVICE=['自主激活','保留现有','激活全部可用','指定新增']
ACTIONS={'start':'准备出发','resume':'继续未完对局','done':'目标已达成','conflict':'目标与当前状态冲突','paused':'已暂停','observation_failed':'场景核查失败，进度已保存',
         'victory':'本局通关','death':'本局阵亡','stalled':'行动停滞','replanning':'核对进度','dark_cleared':'黑暗小骨已击败',
         'objective_missed':'本局结束，尚有指定目标未完成','error':'执行异常'}
ENDINGS={'mirror':'主线','dark':'黑暗小骨','emperor':'国王','secret':'黑暗小骨与国王'}
def level(k):return CHOICES[k+1] if isinstance(k,int)and -1<=k<=10 else '未开放'
def code(table,value):
    return next(k for k,v in table.items()if v==value)
def newest(work=WORK):
    good=[]
    for p in (work/'campaigns').glob('*/latest.dat'):
        if not p.is_file()or p.is_symlink()or p.stat().st_size<=0:continue
        report=fetch(p.parent/'report.json',{})
        if report.get('runs') and report['runs'][-1].get('verified'):
            good.append(p)
    return max(good,key=lambda p:p.stat().st_mtime_ns,default=None)
RUNTIMES={'standard':'原设置','guarded':'启用资源保护','single':'资源保护与单作业线程','scene-check':'场景读取核对 · 全量','scene':'场景读取试验 · 抽检'}

def command(name,goal_file,source,limit,only=False,runtime='standard'):
    if runtime not in RUNTIMES:raise ValueError('未知运行环境')
    if limit<0:raise ValueError('局数不能为负数')
    args=[sys.executable,'-B','-u','-m','pilot.autoplay','--name',name,'--goal',str(goal_file),'--runs',str(limit)]
    if source is None:args+=['--blank']
    else:args+=['--source',str(source)]
    if only:args+=['--inspect']
    if runtime!='standard':args+=['--runtime',runtime]
    return args
def numbered(p,stem):
    try:return max(p.glob(stem+'-*'),key=lambda f:int(f.name.split('-')[-1]),default=None)
    except (OSError,ValueError):return None
def describe(snap,decision,report,live,budget=None):
    out=[]
    if snap:
        w=World.observe(snap)
        out+=['未完对局　'+level(w.current) if w.continued else '从城堡出发' if w.tutorial else '从教学开始',
              '普通通关　'+('是'if w.normal else'否')+'　　最高通关　'+('未通关魔镜'if w.highest<0 else level(w.highest)),
              '魔石 '+str(w.quartz)+'　 天赋 '+str(sum(w.witch))+'/72　 科技 '+str(w.active.bit_count())+' 项',
              '已解锁 '+str(len(w.owned))+'　 仍缺 '+str(len(w.missing))+'　 已救援 '+str(w.allies.bit_count())+'/4',
              '黑暗小骨　'+(level(w.hidden)if w.hidden>=0 else'未记录')+'　 国王　'+('已击败' if w.emperor else'未记录')]
        if w.continued:out+=['存档生命 '+str(w.health)+'　'+str(snap.get('first')or '小骨')+' / '+str(snap.get('second')or '空')]
    if decision:
        heading='本次计划' if decision.get('next') else '核验结果'
        out+=['',heading+'　'+ACTIONS.get(decision['action'],decision['action'])]
        step=decision.get('next')
        if step:out+=['下一局　'+level(step['difficulty'])+'　'+ENDINGS[step['ending']]]
        out+=decision.get('reasons',[])[:4]
        n=len(decision.get('missing',[]))
        if n:out+=[f'目标装备还差 {n} 件']
        if budget:
            out+=['预计升级花费 '+str(budget['quoted'])+' 魔石　预留 '+str(budget['reserve'])]
            names=set(budget.get('requested_devices',()))
            if names:out+=['拟激活　'+'、'.join(v for k,v,_ in TECH if k in names)]
    if report and report.get('runs'):
        history=report['runs']
        out+=['',f'重新载入通过 {len(history)} 局']
        for x in history[-4:]:
            st=ACTIONS.get(x['status'],x['status'])
            out+=[f"第 {x['run']} 局　{level(x['difficulty'])}　{st}"]
        last=history[-1]
        check=report.get('assessment')
        if check:
            if check['goal_met']:
                out+=['本次指定目标均已核实']
            else:
                names={'challenge':'本局难度与首领','story':'通关进度','dark':'黑暗小骨','emperor':'国王',
                       'equipment':'目标装备','rescue':'伙伴救援'}
                out+=['待完成　'+'、'.join(names.get(k,k)for k in check['remaining'])]
                if check.get('missing'):
                    items=check['missing']
                    brief='、'.join(x.split('|')[-1]for x in items[:4])
                    out+=['未解锁　'+brief+(' 等 '+str(len(items))+' 件'if len(items)>4 else '')]
        if last.get('devices_unconfirmed'):
            absent=last['devices_unconfirmed']
            out+=['未确认激活　'+'、'.join(v for k,v,_ in TECH if k in absent)]
        if last.get('clock'):
            from pilot.clock_readout import describe as describe_clock
            out+=[describe_clock(last['clock'])]
        if last.get('phase_verification'):
            phase=last['phase_verification']
            out+=['另启游戏重现魔镜城堡可用科技。标题读档与城堡阶段分开保存。']
            tech_names={k:v for k,v,_ in TECH}
            out+=['在城堡显示　'+'、'.join(tech_names.get(k,k)for k in phase['visible_only_in_castle'])]
        if last.get('scene_reads'):
            a=last['scene_reads']
            if a.get('verified'):
                out+=['场景查找共 '+str(a['calls'])+' 次，核对 '+str(a['compared'])+' 次，直接使用 '+str(a['candidate'])+' 次']
            else:
                out+=['场景读取核验未通过，保留本次已验证存档，暂停后续运行。']
        if last.get('checkpoint_changes'):
            out+=['暂停时采用游戏保存点的余额。']
            for k,v in last['checkpoint_changes'].items():
                out+=[k+'　现场 '+str(v['live'])+' → 存档 '+str(v['save'])]
    if live:
        out+=['',f"最近观测　{live.get('chapter')or '城堡'}　房间 {live['room']}",
            f"生命 {round(live['hp'])} / {round(live['maxHp'])}　金币 {live['gold']}　骨粉 {live['bones']}",
            f"头骨　{live.get('skull')or '空'} / {live.get('nextSkull')or '空'}",
            '当前动作　'+str(live.get('why')or '过场')]
    return '\n'.join(out)
class CampaignDesk:
    def __init__(self,owner,show=True):
        self.owner=owner;self.window=q=tk.Toplevel(owner.root)
        q.withdraw();q.title('小骨 · 原生存档与长期目标');q.configure(bg=BG)
        q.geometry(f'{min(1070,max(930,q.winfo_screenwidth()-110))}x{min(790,max(640,q.winfo_screenheight()-110))}')
        q.minsize(930,650);q.protocol('WM_DELETE_WINDOW',self.close)
        self.proc=None;self.handle=None;self.folder=None;self.stop_pending=False;self.last_text=None
        self.inspect_only=False;self.closing=False;self.closed=False;self.snap=None;self.timer=None
        var=lambda v='':tk.StringVar(q,value=v)
        self.source=var();self.blank=tk.BooleanVar(q,True);self.scope=var(MANY);self.goal=var('魔镜 10')
        self.dark=tk.BooleanVar(q);self.king=tk.BooleanVar(q);self.help=tk.BooleanVar(q)
        self.hidden=var('魔镜 0');self.limit=var('0');self.runtime=var(RUNTIMES['standard']);self.aim=var('均衡');self.shop=var('策略精选')
        self.invest=var(INVEST[0]);self.device=var(DEVICE[0]);self.style=var('自主配装')
        self.levels=[tk.StringVar(q,value=str(i))for i in CAPS];self.enable=[tk.BooleanVar(q)for _ in TECH]
        self.states={};self.controls={};self.tabs={};self.status=var('就绪');self.instruction=var('从新档或副本出发，游戏始终在隔离目录中运行。')
        self.bundle_keys={};self.entries=roster();_,self.groups=packs()
        for head,members in self.groups.items():
            for key in members:self.bundle_keys[key]=head
        header=panel(q,BG);header.pack(fill='x',padx=20,pady=(12,4))
        label(header,'原生存档',MINT,16,True).pack(side='left')
        label(header,'   /   自主游玩',MUTED,11).pack(side='left')
        label(header,fg=GOLD,size=10,textvariable=self.status).pack(side='right')
        origin=panel(q);origin.pack(fill='x',padx=20,pady=7)
        check(origin,'全新存档',self.blank,self.source_change).pack(side='left',padx=9,pady=7)
        self.input=entry(origin,self.source);self.input.pack(side='left',fill='x',expand=True,ipady=4,padx=(3,10))
        button(origin,'选择存档',self.choose).pack(side='left',padx=(0,8))
        button(origin,'续上次副本',self.resume).pack(side='left',padx=(0,9))
        bottom=panel(q,BG);bottom.pack(side='bottom',fill='x',padx=20,pady=(4,14))
        self.go=button(bottom,'自主出发',lambda:self.start(False),True);self.go.pack(side='right')
        self.preview=button(bottom,'只读评估',lambda:self.start(True));self.preview.pack(side='right',padx=7)
        self.stop=button(bottom,'安全暂停',self.request_stop);self.stop.pack(side='right');self.stop.config(state='disabled')
        label(bottom,textvariable=self.instruction,fg=MUTED,size=9,wraplength=495,justify='left').pack(side='left',fill='x',expand=True)
        body=panel(q,BG);body.pack(fill='both',expand=True,padx=20,pady=7)
        left=panel(body,BG);left.pack(side='left',fill='both',expand=True,padx=(0,12))
        right=panel(body,width=399);right.pack(side='right',fill='both');right.pack_propagate(False)
        info=panel(right);info.pack(fill='x',padx=14,pady=(13,5))
        label(info,'存档与计划',MINT,12,True).pack(side='left')
        button(info,'记录目录',self.open_folder).pack(side='right')
        tv=panel(right);tv.pack(fill='both',expand=True,padx=(14,7),pady=(3,12))
        self.text=tk.Text(tv,background=PANEL,foreground=FG,font=(F,10),spacing1=3,spacing3=2,wrap='word',relief='flat',
                         selectbackground=BORDER,width=28,height=8)
        sb=ttk.Scrollbar(tv,orient='vertical',command=self.text.yview)
        sb.pack(side='right',fill='y');self.text.config(yscrollcommand=sb.set);self.text.pack(side='left',fill='both',expand=True)
        bar=panel(left,BG);bar.pack(fill='x',pady=(0,7))
        for title,make in [('目标',self.objectives),('装备',self.inventory),('天赋',self.skills),('科技',self.machines)]:
            tab=button(bar,title,lambda k=title:self.select(k));tab.pack(side='left',padx=(0,6))
            page=panel(left);make(page);self.tabs[title]=(tab,page)
        self.source_change();self.select('目标')
        self.note('选择“只读评估”可以先检查存档和目标是否相容。选择“自主出发”会直接评估并开始游戏。\n\nAI 只操作独立副本。切换目标时可选“续上次副本”，从游戏最后确认的保存点重新规划。\n\n继续未完成的游戏时，当前天赋、难度和装备以原存档为准。新天赋与科技在之后可用的城堡界面办理。\n\n单局挑战在一次游戏后停止。多局推进会反复结算，直至确认目标、达到上限或检测到无法推进的状态。')
        if show:q.deiconify()
    def select(self,k):
        for name,(b,p)in self.tabs.items():
            b.config(fg=BG if k==name else FG,bg=MINT if k==name else FIELD);p.pack_forget()
        self.tabs[k][1].pack(fill='both',expand=True)
    def note(self,value):
        if value==self.last_text:return
        y=self.text.yview()[0]if self.last_text else 0.
        self.last_text=value;self.text.config(state='normal');self.text.delete('1.0','end');self.text.insert('end',value)
        self.text.config(state='disabled');self.text.yview_moveto(y)
    def objectives(self,p):
        shell=panel(p);shell.pack(fill='both',expand=True,padx=16,pady=12)
        for r in range(2):shell.columnconfigure(r,weight=1,uniform='goal')
        def pair(n,items):
            for c,(name,var,choices)in enumerate(items):
                cell=panel(shell);cell.grid(column=c,row=n,sticky='ew',padx=(0 if c==0 else 10,0))
                self.controls[name]=field(cell,name,var,choices,w=13)
        pair(0,[('游玩方式',self.scope,[MANY,ONE]),('目标难度',self.goal,CHOICES+[NO_LEVEL])])
        pair(1,[('决策偏好',self.aim,list(AIMS.values())),('构筑倾向',self.style,list(STYLES.values()))])
        pair(2,[('局数上限 · 0 表示不限',self.limit,None),('装备解锁',self.shop,list(POLICIES.values()))])
        row=panel(shell);row.grid(row=3,column=0,columnspan=2,sticky='ew',pady=(4,4))
        check(row,'救援全部伙伴',self.help).pack(side='left')
        check(row,'挑战国王',self.king).pack(side='left',padx=8)
        row=panel(shell);row.grid(row=4,column=0,columnspan=2,sticky='ew')
        check(row,'挑战黑暗小骨',self.dark,self.update_scope).pack(side='left')
        self.dark_box=ttk.Combobox(row,textvariable=self.hidden,values=CHOICES[1:],width=12,state='disabled',font=(F,10))
        self.dark_box.pack(side='left',padx=(10,0))
        row=panel(shell);row.grid(row=5,column=0,columnspan=2,sticky='ew',pady=(6,0))
        label(row,text='运行环境',fg=FG,size=10).pack(side='left')
        self.engine=ttk.Combobox(row,textvariable=self.runtime,values=list(RUNTIMES.values()),width=24,state='readonly',font=(F,10))
        self.engine.pack(side='left',fill='x',expand=True,padx=(10,0))
        self.hint=tk.StringVar(self.window)
        label(shell,textvariable=self.hint,fg=GOLD,size=9,wraplength=405,justify='left').grid(row=6,column=0,columnspan=2,sticky='ew',pady=(12,0))
        self.scope.trace_add('write',self.update_scope);self.goal.trace_add('write',self.update_scope)
        self.update_scope()
    def update_scope(self,*_):
        one=self.scope.get()==ONE
        self.dark_box.config(state='readonly' if self.dark.get()and not one else'disabled')
        self.controls['局数上限 · 0 表示不限'].config(state='disabled'if one else'normal')
        if one and self.goal.get()in CHOICES[1:]:self.hidden.set(self.goal.get())
        self.hint.set('按指定难度挑战一次，已完成的首领也会再次尝试。不会跳过当前存档的解锁条件。'if one else
                      '选定难度作为长期通关目标。黑暗小骨的最低难度可单独指定。开启全收集后，主线通关仍会继续推进缺失装备。')
    def inventory(self,p):
        box=panel(p);box.pack(fill='both',expand=True,padx=13,pady=12)
        field(box,'解锁策略',self.shop,list(POLICIES.values()))
        label(box,'双击条目可依次切换自由、目标和排除。祭坛装备按整套选择。',MUTED,9,wraplength=400,justify='left').pack(fill='x',pady=(0,7))
        table=panel(box);table.pack(fill='both',expand=True)
        tree=self.gear=ttk.Treeview(table,columns=('title','scope','rule'),show='headings',height=6,selectmode='extended')
        for key,title,width in [('title','装备或祭坛',178),('scope','存档状态',94),('rule','偏好',75)]:
            tree.heading(key,text=title);tree.column(key,width=width,minwidth=55,anchor='w',stretch=True)
        scroll=ttk.Scrollbar(table,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');tree.pack(side='left',fill='both',expand=True)
        for k in ('目标','排除','自由'):tree.tag_configure(k,foreground={'目标':MINT,'排除':HOT,'自由':FG}[k])
        tree.bind('<Double-1>',self.cycle)
        row=panel(box);row.pack(fill='x',pady=(9,2))
        for act in ('目标','排除','自由'):
            button(row,act,lambda a=act:self.mark(a)).pack(side='left',padx=(0,7))
        self.equipment_view()
    def equipment_view(self):
        data=self.snap or {};owned=set(data.get('unlocked',[]));missing=set(data.get('missing',[]));locked=set(data.get('unavailable',[]))
        keys=dict(self.entries);keys.update(packs()[0])
        for k in sorted(owned|missing|locked):keys.setdefault(k,dict(label=k.split('|')[-1]))
        sel=self.gear.selection()
        for k in self.gear.get_children():self.gear.delete(k)
        for k in keys:
            if k in self.bundle_keys and k not in self.groups:continue
            members=set(self.groups.get(k,[k]))
            if not data:state='待读取'
            elif members&locked or not (members & (owned|missing)):state='未开放'
            elif members<=owned:state='已解锁'
            else:state='可收集' if len(members)==1 else str(len(members&owned))+' / '+str(len(members))
            title=keys[k].get('label',k)+(f' · 祭坛 {len(members)} 件' if k in self.groups else '')
            rule=self.states.get(k,'自由')
            self.gear.insert('',tk.END,iid=k,values=(title,state,rule),tags=(rule,))
        self.gear.selection_set([k for k in sel if self.gear.exists(k)])
    def mark(self,mode):
        for k in self.gear.selection():
            self.states[k]=mode
            v=self.gear.item(k,'values')
            self.gear.item(k,values=(v[0],v[1],mode),tags=(mode,))
        if mode=='目标'and self.gear.selection():self.shop.set(POLICIES['targets'])
    def cycle(self,event):
        k=self.gear.identify_row(event.y)
        if k:
            self.gear.selection_set(k)
            self.mark({'目标':'排除','排除':'自由','自由':'目标'}[self.states.get(k,'自由')])
    def skills(self,p):
        box=panel(p);box.pack(fill='both',expand=True,padx=15,pady=12)
        field(box,'魔女天赋',self.invest,INVEST)
        g=panel(box);g.pack(fill='x')
        for c in (0,1):g.columnconfigure(c,weight=1,uniform='talent')
        for i,t in enumerate(TRAITS):
            item=panel(g);item.grid(row=i//2,column=i%2,sticky='ew',pady=4,padx=(0,8))
            label(item,t.label,FG,10).pack(side='left')
            v=ttk.Combobox(item,values=list(map(str,range(t.maximum+1))),textvariable=self.levels[i],width=3,font=(F,10),state='readonly')
            v.pack(side='right');v.bind('<<ComboboxSelected>>',lambda e:self.invest.set(INVEST[3]))
        label(box,'上限只限制后续购买。AI 按可用魔石与游戏前置条件分配点数，不降低已购等级。单局默认不新增天赋，可指定上限。',MUTED,9,wraplength=402,justify='left').pack(fill='x',pady=(15,2))
    def machines(self,p):
        box=panel(p);box.pack(fill='both',expand=True,padx=15,pady=12)
        field(box,'魔镜科技',self.device,DEVICE)
        g=panel(box);g.pack(fill='x')
        for c in (0,1):g.columnconfigure(c,weight=1,uniform='tech')
        for i,(_,name,_)in enumerate(TECH):
            item=check(g,name,self.enable[i],lambda:self.device.set(DEVICE[3]))
            item.grid(row=i//2,column=i%2,sticky='ew',padx=(0,4),pady=1)
        label(box,'只尝试游戏当前已开放的设备。已激活的科技保持生效，零天赋不关闭科技。中途接手不会返回城堡重配。',MUTED,9,wraplength=394,justify='left').pack(fill='x',pady=(12,2))
    def source_change(self):
        self.input.config(state='disabled'if self.blank.get()else'normal')
        self.snap=None;self.equipment_view()
    def choose(self):
        path=filedialog.askopenfilename(parent=self.window,title='选择能够正常读取的小骨存档',filetypes=[('本地存档','*.dat'),('所有文件','*.*')])
        if path:self.blank.set(False);self.source.set(path);self.source_change()
    def resume(self):
        p=newest()
        if not p:
            self.instruction.set('当前工作区还没有通过重新载入检查的副本。');return
        self.blank.set(False);self.source.set(str(p));self.source_change()
        self.instruction.set('已选择最近通过核验的副本，出发时将重新读取。')
    def parameters(self):
        one=self.scope.get()==ONE
        diff=CHOICES.index(self.goal.get())-1 if self.goal.get()in CHOICES else None
        if one and diff is None:raise ValueError('单局挑战需要指定难度。')
        if one and diff==-1 and (self.dark.get()or self.king.get()):raise ValueError('隐藏章节需要魔镜难度。')
        if not one and diff is None and not any((self.dark.get(),self.king.get(),self.help.get(),self.shop.get()in (POLICIES['collect'],POLICIES['targets']))):
            raise ValueError('请选择至少一项长期目标。')
        n=1 if one else int(self.limit.get())
        if n<0:raise ValueError('局数上限应为非负整数。')
        invest=INVEST.index(self.invest.get())
        cap=(0,)*12 if invest==2 else tuple(int(v.get())for v in self.levels)if invest==3 else None
        device=DEVICE.index(self.device.get())
        devices=('auto','keep','all')[device]if device<3 else tuple(x[0]for x,v in zip(TECH,self.enable)if v.get())
        def members(action):
            return tuple(sorted({m for k,v in self.states.items()if v==action for m in self.groups.get(k,[k])}))
        gear=code(POLICIES,self.shop.get());targets=members('目标')if gear=='targets'else ()
        goal=Goal(clear=None if one else diff,challenge=diff if one else None,emperor=self.king.get(),
            dark=(diff if one else CHOICES.index(self.hidden.get())-1)if self.dark.get()else None,
            rescue=15 if self.help.get()else 0,equipment=gear,targets=targets,exclude=members('排除'),
            style=code(STYLES,self.style.get()),emphasis=code(AIMS,self.aim.get()),witch_cap=cap,
            buy_talents=invest!=1,devices=devices)
        src=None
        if not self.blank.get():
            if not self.source.get().strip():raise ValueError('请选择要读取的存档。')
            src=Path(self.source.get().strip()).resolve(strict=True)
            if not src.is_file()or not src.stat().st_size:raise ValueError('存档为空或不是文件。')
        return goal,src,n
    def start(self,only):
        if self.proc is not None:return
        try:
            goal,source,n=self.parameters()
            if self.owner.proc is not None or running():raise ValueError('已有小骨实例在运行，本次不会接管运行中的游戏。')
            if not (ROOT/'bin/SkulGym.dll').is_file():raise ValueError('请先按使用说明构建本地插件。')
            if not (SOURCE/'Skul.exe').is_file():raise ValueError('找不到游戏，请设置 SKUL_SOURCE 后重新启动。')
            WORK.mkdir(exist_ok=True,parents=True)
            if (WORK/'STOP').exists():raise ValueError('本地工作区仍有全局停止标记。')
            name=time.strftime('native-%Y%m%d-%H%M%S-')+secrets.token_hex(3)
            cfg=WORK/(name+'.json')
            with cfg.open('x',encoding='utf8')as f:json.dump(asdict(goal),f,ensure_ascii=False,indent=2)
            log=WORK/(name+'.log');self.handle=log.open('xb')
            self.proc=subprocess.Popen(command(name,cfg,source,n,only,code(RUNTIMES,self.runtime.get())),cwd=ROOT,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),stdin=subprocess.DEVNULL,
                env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1'),stdout=self.handle,stderr=subprocess.STDOUT)
            self.folder=WORK/'campaigns'/name;self.goal_used=goal;self.log=log;self.inspect_only=only
            self.stop_pending=False;self.snap=None;self.set_busy(True)
            self.note('正在准备独立游戏目录，首次使用需要校验文件。')
            self.status.set('读取中');self.instruction.set('只读评估不会开始游戏。'if only else'后台运行中。本次配置已固定，修改将在下次出发时生效。')
            self.timer=self.window.after(650,self.update)
        except Exception as e:
            if self.handle and self.proc is None:self.handle.close();self.handle=None
            messagebox.showerror('未开始',str(e),parent=self.window)
    def set_busy(self,busy):
        for b in [self.go,self.preview,self.owner.play]:b.config(state='disabled' if busy else 'normal')
        self.stop.config(state='normal'if busy and not self.inspect_only else'disabled')
    def request_stop(self):
        if not self.proc:return
        self.stop_pending=True;self.stop.config(state='disabled')
        self.instruction.set('正在安全暂停，请等待游戏写出并重新载入独立保存点。')
        if self.folder.is_dir():(self.folder/'STOP').touch(exist_ok=True)
    def open_folder(self):
        if self.folder and self.folder.is_dir():os.startfile(self.folder)
        else:self.instruction.set('第一次执行后，这里可以打开本次计划和核验记录。')
    def read_panel(self):
        cur=self.folder;closed=numbered(cur,'reopen');active=numbered(cur,'play')
        snap=fetch(closed/'observed.json',{})if closed else{}
        if not snap:snap=fetch(cur/'initial/observed.json',{})
        if not snap:return
        if self.snap!=snap:self.snap=snap;self.equipment_view()
        result=fetch(cur/'report.json',{})
        decision=fetch(cur/'plan.json',{})
        latest=fetch(active/'latest.json',{})if active else{}
        budget=None
        if self.inspect_only:
            dec=plan(World.observe(snap),self.goal_used)
            if dec.action in ('start','resume'):budget=preferences(snap,self.goal_used,dec)[1]
            decision=dec.dump()
        else:
            departure=fetch(active/'departure.json',{})if active else{}
            if result.get('status')=='replanning' or not result:budget=departure.get('costs')
            if result.get('decision'):decision=result['decision']
        if self.proc and not self.inspect_only:self.status.set('正在复核'if self.stop_pending else'自主游玩中')
        self.note(describe(snap,decision,result,latest,budget))
    def update(self):
        if not self.proc or self.closed:return
        rc=self.proc.poll()
        try:
            if self.stop_pending and self.folder.is_dir() and not (self.folder/'STOP').exists():self.request_stop()
            self.read_panel()
        except Exception as e:
            self.instruction.set('读取进度时遇到问题　'+str(e)[:76])
        if rc is None:self.timer=self.window.after(900,self.update);return
        self.proc=None;self.handle.close();self.handle=None;self.set_busy(False)
        summary=fetch(self.folder/'report.json',{})
        if rc!=0 or not summary:
            self.status.set('未完成')
            with self.log.open('rb')as f:
                f.seek(max(0,self.log.stat().st_size-3400));lines=f.read().decode('utf8','replace').strip().splitlines()
            error=lines[-1]if lines else '未返回有效核验结果'
            self.instruction.set('检查记录目录。后续接管只读取通过核验的副本。')
            self.note('执行未完成\n\n'+error+'\n\n若存在已核验的保存点，可通过“续上次副本”继续。')
        else:
            self.status.set('只读评估完成' if self.inspect_only else ACTIONS.get(summary.get('status'),summary.get('status')))
            self.instruction.set('已核验原档完整性。本次仅评估目标。' if self.inspect_only else
                '已核验独立保存点。可续上次副本。'if summary.get('latest')else '本次未开始新的游戏。')
        if self.closing:self.close()
    def close(self):
        if self.proc:
            self.closing=True;self.request_stop();return
        self.closed=True
        if self.timer:
            try:self.window.after_cancel(self.timer)
            except tk.TclError:pass
        self.owner.native_desk=None;self.window.destroy()
