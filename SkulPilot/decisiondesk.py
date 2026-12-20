"""Local read-only decision inspection for live and completed SkulPilot sessions."""
from __future__ import annotations
import json, math, re, threading, queue, collections
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from pilot.receipts import examine
from moneytrail import unit

TYPES=('全部','开局搭配','金币交易','永久解锁','头骨和觉醒','装备与精华','刻印','黑暗技能','分解','路线与服务')
STATES=('已发出','所有记录','仅计划','未获确认')
CURRENCY={'Gold':'金币','Bone':'骨粉','DarkQuartz':'魔石','HeartQuartz':'心脏魔石'}
CHECK={'yes':'已回读','unconfirmed':'未确认','unscored':'未判定','':'未确认'}
REASONS={
    'planned collection':'按计划购入','temporary exchange':'临时换装以入池','outside collection plan':'不在本档清单内',
    'wait for better terms':'这次先暂缓','restore after unlock':'解锁后换回原装备','reserve progression':'预留成长开支',
    'earned castle ally':'已解救的伙伴','available through owned expansion':'已拥有的扩展',
    'avoid bundle':'暂缓整组','compare complete bundle':'比较整组掉落与换头收益','defer level':'保留升级资源',
    'claim displayed item':'领取当前物品','save limited claim':'保留领取次数','scarce claim plan':'重新比较领取机会',
    'opening estimate':'开局估值','combined item value':'开局组合收益','equipment delta':'整套换装差值',
    'reserve food':'保留补血费','healing':'补充生命','fund awakening':'换成觉醒资源','insufficient':'余额不足',
    'protect future pool':'保护后续掉落池','reach inscription breakpoint':'补齐刻印等级','compare skull pairs':'比较两种换头方案',
    'two inscription levels':'两个刻印槽合购','pair completes set':'联购补齐套装','route':'路线价值',
    'long horizon':'后续掉落收益','player exclusion':'玩家已排除','defer: sparse evidence':'样本少，暂缓',
    'quintessence':'比较精华效果','save funds':'暂留预算','main skull evolution':'强化主力','potion':'生命恢复',
    'joint equipment and inscription':'装备和刻印合购','joint shelf allocation':'同时比较多件物品',
    'value of new shelf':'重抽预期收益','conditional inscription draw':'指定刻印的抽取收益',
    'optional service':'可选服务','spare fragments':'使用剩余骨粉','preserve next awakening':'留足下次觉醒费用',
    'allocate fragments to both skulls':'分配双头骨觉醒费用','planned allocation':'预算内的升级组合','defer level':'延后升级',
    'keep run intact':'保留现有配装','reserve next loadout':'给下次开局留魔石','salvage inferior':'分解低收益装备',
    'unlock off':'关闭永久解锁','already unlocked':'已经解锁','no action':'暂不采用','insufficient funds':'余额不足',
    'outside current area':'在区域外','no visible inscription':'没有可识别的刻印','search missing synergy':'比较刷新收益',
    'another prompt has focus':'交互焦点重叠','max inscription':'强化已满刻印','no feasible set':'未找到可行组合',
    'take second':'补充第二件','preserve coins':'保留金币',
}
SERVICES={'duplicate':'复制装备','buff':'增益','cleanse':'净化','fragments':'骨粉','meal':'补血','skull':'头骨','essence':'精华',
    'supplies':'补给','guard':'防护','PurchasedMaxHealth':'体力上限','LifeChange':'生命恢复','PurchasedShield':'护盾',
    'RageBuff':'狂怒增益','Curse':'诅咒'}
def label_for(q,cn,caption):
    if not q:return '—'
    if q.startswith('service '):
        _,_,key=q.partition(' ')
        return '服务 · '+SERVICES.get(key,cn(key))
    if q.startswith('inscription draw'):return '抽取指定刻印'
    if q=='DroppedRandomInscriptionItemBox':return '开启刻印宝箱'
    return caption(q)
def charge(b):
    n=b.get('price',0)
    return f"{n:,} {CURRENCY.get(unit(b),unit(b))}".strip() if n else '—'
def reason(b):
    key=b.get('reason','')
    if key.startswith('planned '):return '骨墓的预期收益'
    return REASONS.get(key,key or '—')
def name_for(b,cn,caption):
    offer=b.get('offer') or ''
    if offer.startswith('Item|') and b.get('currency')=='DarkQuartz' and b.get('price',0)>0:
        return ('可比较' if b['value']>0 else '暂缓')+' · '+cn(offer.split('|')[1])
    return label_for(b.get('action',''),cn,caption)
def event(q):
    tag,_,act=q['chosen'].partition(' ')
    chosen=next((v for v in q.get('bids',[])if v['action']==act),{})
    return tag,act,chosen
def classes(q):
    tag,act,bid=event(q)
    bids=q.get('bids',[])
    word=act.partition(' ')[0]
    out={'全部'}
    if word in ('pair','start'):out.add('开局搭配')
    if unit(bid)=='Gold' and bid.get('price',0)>0:out.add('金币交易')
    if word=='unlock'or any((b.get('kind')=='MythologyAlter' or b.get('currency')=='DarkQuartz' and b.get('price',0)>0 and (b.get('offer')or '').startswith(('Item|','Weapon|','Quintessence|')))for b in bids):out.add('永久解锁')
    if word in ('Weapon','awaken','bones','bone','Grave','pair','DeterminedGrave'):out.add('头骨和觉醒')
    if word in ('Item','Quintessence','salvage','start','unlock'):out.add('装备与精华')
    if word in ('glyph','enhance','inscription') or ' + glyph ' in str(bid.get('extra','')):out.add('刻印')
    if word in ('dark','ability'):out.add('黑暗技能')
    if word in ('bones','salvage'):out.add('分解')
    if word in ('service','visit','receive','gate','story','return','continue','altar','select','rack'):out.add('路线与服务')
    return out
def notes(b,cn):
    extra=b.get('extra')or ''
    text=b.get('reason','')
    if 'priority='in extra:
        val=dict(re.findall(r'([a-z_]+)=([+\-0-9.]+)',extra))
        if all(k in val for k in ('live','future','wait','expense','seen','priority','reserve','deferred')):
            return [f"当局换装贡献 {val['live']}，后续掉落池贡献 {val['future']}。此前在 {val['seen']} 局见过这件装备。",
                    f"再次等待的代价 {val['wait']}，延期修正 {val['deferred']}，支出代价 {val['expense']}。支付后至少保留 {val['reserve']} 魔石。",
                    f"综合优先度 {val['priority']}。还要比较实际价格、同场候选和换掉原装备的风险。分数不能直接换算成通关率。"]
    if b.get('kind')=='MythologyAlter':
        bundle=[row.split('|')[1]for row in str(b.get('offer')or'').split('\t')if row.count('|')>=4]
        return ['祭坛按整组判断。领取头骨会把配套的四件装备同时加入掉落池。','　·　'.join(map(cn,bundle))]
    if extra.startswith('replay delta '):
        return ['历史消耗序列估算的续航边际值为 '+extra.split(' / ')[0].split(' ')[-1]+'，另计输出、技能槽和升阶费用。','　·　'.join(extra.split(' / ')[1:])]
    if extra.startswith('n='):
        vals=dict(re.findall(r'([a-z_]+)=([+\-0-9.]+)',extra))
        try:
            mean=float(vals['pool_delta']);risk=float(vals['robust']);frac=float(vals['positive']);one=float(vals['single_delta'])
            pressure=1.5+min(4,b.get('price',0)/900)
            lines=[f"在 {vals['n']} 套背包上与 {vals['tier']} 种同品质候选比较。平均变化 {mean:+.2f}，扣除波动后 {risk:+.2f}。",
                f"保守分需达到 {pressure:.2f}。估计有利的配装占 {frac:.0%}，要求至少 60%。单件优势 {one:+.2f}，要求至少 10。"]
            if 'variants' in vals:lines.append('随机刻印按 '+vals['variants']+' 种可能组合取样估计。')
            lines.append('另需支付后保留 20 魔石，并符合本档解锁和个人排除设置。显示值已四舍五入。')
            return lines
        except (KeyError,ValueError):pass
    if text.startswith('planned '):
        p=re.fullmatch(r'planned (\d+) / next shortfall (\d+) / unlock (\d+)/(\d+) / EV ([-\d.]+)',text)
        if p:
            a,j,y,n,e=p.groups()
            return [f'当前计划投入 {a} 骨粉，下一步仍差 {j}。抽样 {n} 次有 {y} 次达到下一档，新增期望 {e}。']
    if not extra:return []
    g=re.match(r'kit ([\d.\-]+) / observed ([\d.\-]+) / traits ([\d.\-]+) / uncertainty ([\d.\-]+)(.*)',extra)
    if g:
        k,o,t,u,rest=g.groups()
        later=re.search(r'later team ([-+\d.]+) / whole run ([-+\d.]+)',rest)
        rows=[f'初始搭配 {k}，实测修正 {o}，天赋修正 {t}，不确定性扣除 {u}。']
        if later:rows.append(f'后期组合修正 {later[1]}，全程表现修正 {later[2]}。')
        return rows
    g=re.match(r'hold (\S+) / replace active (\S+) / replace other (\S+)',extra)
    if g:return [f'保留双头骨 {g[1]}，换下使用中的头骨 {g[2]}，换下备用头骨 {g[3]}。']
    g=re.match(r'samples (\d+) / slots (\d+) / expected ([-.\d]+) / cost ([-.\d]+) / useful ([-.\d]+)',extra)
    if g:return [f'按 {g[1]} 个候选和 {g[2]} 个位置估算，增益 {g[3]}，成本折分 {g[4]}，可能有用的比例约 {float(g[5]):.0%}。']
    g=re.match(r'(.*?) / spend (\d+) of (\d+) / sets (\d+) / net ([-.\d]+)',extra)
    if g:
        gear,_,glyphs=g[1].partition(' + glyph ')
        names=lambda x:'、'.join(cn(i.strip())for i in x.split(' + ') if i.strip())
        return ['组合包括 '+names(gear)+('，配合刻印 '+names(glyphs)if glyphs else '')+'。',
            f'在 {g[3]} 可用金币中计划支出 {g[2]}，比较 {g[4]} 种组合，估计净增益 {g[5]}。下一次交互前会重新规划。']
    g=re.match(r'steps (\d+)\+(\d+) / cost (\d+)',extra)
    if g:return [f'计划让当前和备用头骨分别觉醒 {g[1]}、{g[2]} 次，总共需要 {g[3]} 骨粉。']
    g=re.match(r'L(\d+) -> (\d+) / (\d+) of (\d+) / (.+)',extra)
    if g:
        plan='、'.join(cn(z.split('+')[0].strip())+' +'+z.split('+')[1] for z in g[5].split(',') if '+'in z)
        return [f'当前 {g[1]} 级，计划升至 {g[2]} 级。整组使用 {g[3]} / {g[4]} 心脏魔石。',plan]
    if extra=='vacant':return ['背包有空位。']
    if b.get('replace',-1)>=0 and ' ' not in extra and not b.get('discard'):
        return ['换下 '+cn(extra)+'。']
    return []
def receipt_text(row,cn):
    if not row:return '尚无回读。'
    if row.get('confirmed')!='yes':
        return '没有对应的回读规则。' if row.get('confirmed')=='unscored' else '在下一次操作前未读到匹配变化。不能据此认定操作成功。'
    effects=[]
    for key,dest,n in [('gold','after_gold','金币'),('dark_quartz','after_dq','魔石'),('bones','after_bones','骨粉'),('hp','after_hp','生命')]:
        a,b=row.get(key),row.get(dest)
        if a!=b and isinstance(a,(int,float)) and isinstance(b,(int,float)):
            effects.append(f'{n} {a:,g} → {b:,g}')
    for key,mark in [('incoming','获得'),('outgoing','移出')]:
        if row.get(key):effects.append(mark+' '+'、'.join(cn(x) for x in row[key].split('|')))
    return f"第 {row['after_frame']:,} 帧"+('，'+'，'.join(effects) if effects else '读到匹配状态')+'。'
def snapshots(root):
    with (root/'decisions.jsonl').open('rb') as f:
        for raw in f:
            if not raw.endswith(b'\n'):continue
            try:r=json.loads(raw)
            except ValueError:continue
            if isinstance(r,dict) and isinstance(r.get('frame'),int) and isinstance(r.get('chosen'),str)and isinstance(r.get('bids'),list):yield r


class DecisionDesk:
    def __init__(self,parent,folder,cn,caption,live=False):
        from desktop import label,panel,button,entry,BG,PANEL,FIELD,FG,MINT,MUTED,GOLD,HOT,F
        self.path=Path(folder);self.cn=cn;self.caption=caption
        self.win=w=tk.Toplevel(parent);w.title('决策明细  ·  '+self.path.name)
        w.configure(bg=BG);w.geometry('1130x742');w.minsize(936,610)
        self.kind=tk.StringVar(w,'全部');self.filter=tk.StringVar(w,'已发出');self.find=tk.StringVar(w,'')
        self.status=tk.StringVar(w);self.tally=tk.StringVar(w);self.focus=tk.StringVar(w);self.stats=tk.StringVar(w)
        self.coin=tk.StringVar(w);self.anchor=tk.StringVar(w)
        self.data=[];self.lookup={};self.pending=None;self.tool=queue.SimpleQueue()
        self.busy=self.closed=self.confirmed=False;self.selected=None;self.anchorId=None;self.active=False
        self.first_open=True;self.live=live;self.line=None
        w.protocol('WM_DELETE_WINDOW',self.close);w.bind('<Escape>',lambda e:self.close())
        top=panel(w,BG);top.pack(fill='x',padx=19,pady=(14,6))
        label(top,'决策明细',MINT,15,True).pack(side='left')
        label(top,self.path.name,MUTED,10).pack(side='left',padx=(14,0))
        button(top,'重新读取',self.reload).pack(side='right')
        label(top,fg=GOLD,size=9,textvariable=self.status).pack(side='right',padx=12)
        tools=panel(w);tools.pack(fill='x',padx=16,pady=(3,10))
        form=panel(tools);form.pack(fill='x',padx=12,pady=9)
        for name,var,choices,width in [('类型',self.kind,TYPES,12),('范围',self.filter,STATES,10)]:
            label(form,name,MUTED,9).pack(side='left')
            c=ttk.Combobox(form,textvariable=var,values=choices,width=width,state='readonly',font=(F,10))
            c.pack(side='left',padx=(6,14));c.bind('<<ComboboxSelected>>',self.new_filter)
        label(form,'帧号、物品或动作',MUTED,9).pack(side='left')
        self.query=entry(form,self.find,18);self.query.pack(side='left',fill='x',expand=True,padx=(8,10))
        button(form,'重置',self.reset).pack(side='left')
        label(form,fg=MINT,size=9,textvariable=self.tally,width=15).pack(side='right',padx=(10,0))
        self.find.trace_add('write',self.debounce)
        body=panel(w,BG);body.pack(fill='both',expand=True,padx=16,pady=(0,6))
        self.events=panel(body);self.events.pack(side='left',fill='y',padx=(0,11))
        self.right=panel(body);self.right.pack(side='left',fill='both',expand=True)
        def table(p,spec,rows):
            wrap=panel(p);wrap.pack(fill='both',expand=rows>7,padx=10,pady=(8,8))
            b=ttk.Treeview(wrap,columns=[q[0]for q in spec],selectmode='browse',show='headings',height=rows)
            bar=ttk.Scrollbar(wrap,orient='vertical',command=b.yview);b.configure(yscrollcommand=bar.set)
            bar.pack(side='right',fill='y');b.pack(fill='both',expand=True)
            for key,text,size in spec:
                b.heading(key,text=text,anchor='w');b.column(key,anchor='w',width=size,minwidth=38,stretch=(key=='act'))
            for tag,fg in [('good',MINT),('cost',GOLD),('low',MUTED),('no',HOT)]:
                b.tag_configure(tag,foreground=fg)
            return b
        self.timeline=table(self.events,[('room','场景',43),('frame','帧',70),('act','选择',179),('ok','记录',67)],12)
        self.timeline.bind('<<TreeviewSelect>>',self.select)
        line=panel(self.events);line.pack(fill='x',padx=11,pady=(1,10))
        button(line,'上一条',lambda:self.step(-1)).pack(side='left')
        button(line,'下一条',lambda:self.step(1)).pack(side='left',padx=6)
        button(line,'末条',self.last).pack(side='right')
        header=panel(self.right);header.pack(fill='x',padx=13,pady=(12,2))
        label(header,fg=GOLD,size=12,bold=True,textvariable=self.focus).pack(fill='x')
        label(header,fg=FG,size=10,textvariable=self.stats).pack(fill='x',pady=(5,2))
        label(header,fg=MUTED,size=9,textvariable=self.coin).pack(fill='x')
        self.bids=table(self.right,[('act','比较候选',191),('value','策略分',70),('cost','价格',93),('reason','依据',149)],5)
        self.bids.bind('<<TreeviewSelect>>',self.show)
        bx=panel(self.right);bx.pack(fill='both',expand=True,padx=10,pady=(1,11))
        self.explain=tk.Text(bx,bg=FIELD,fg=FG,insertbackground=FG,font=(F,10),wrap='word',height=7,width=40,
            relief='flat',padx=12,pady=8,highlightthickness=0,spacing1=2,spacing3=3)
        self.explain.tag_configure('heading',foreground=MINT,font=(F,10,'bold'))
        self.explain.tag_configure('note',foreground=MUTED,font=(F,9))
        roll=ttk.Scrollbar(bx,orient='vertical',command=self.explain.yview)
        self.explain.configure(yscrollcommand=roll.set)
        roll.pack(side='right',fill='y');self.explain.pack(fill='both',expand=True)
        label(w,'可点选任一候选查看估算。策略分只在同一时刻比较，回读匹配不能单独证明因果。',MUTED,9).pack(fill='x',padx=19,pady=(1,11))
        self.reload()
    def close(self):
        if self.closed:return
        self.closed=True
        for task in [self.pending,self.line]:
            if task is not None:
                try:self.win.after_cancel(task)
                except tk.TclError:pass
        self.win.destroy()
    def reset(self):
        self.kind.set('全部');self.filter.set('已发出');self.find.set('');self.apply()
    def new_filter(self,*_):
        if self.kind.get() in ('开局搭配','永久解锁') and self.filter.get()=='已发出':self.filter.set('所有记录')
        self.apply()
    def debounce(self,*_):
        if self.pending is not None:self.win.after_cancel(self.pending)
        self.pending=self.win.after(135,self.apply)
    def load_events(self):
        try:
            finished=(self.path/'result.json').exists() and (self.path/'audit.json').is_file()
            values=list(snapshots(self.path))
            self.tool.put(('rows',values,finished))
            if finished:
                receipts=examine(self.path)
                self.tool.put(('proof',{(r['frame'],r['request']):r for r in receipts},True))
        except Exception as exc:self.tool.put(('error',str(exc)[:68],False))
    def reload(self):
        if self.busy or self.closed:return
        self.busy=True;self.status.set('读取中…')
        threading.Thread(target=self.load_events,daemon=True).start()
        self.line=self.win.after(60,self.drain)
    def drain(self):
        self.line=None
        if self.closed:return
        while not self.tool.empty():
            kind,data,verify=self.tool.get()
            if kind=='error':
                self.status.set('读取失败  '+data);self.busy=False
            elif kind=='rows':
                self.data=data;self.lookup={};self.confirmed=False;self.filters=[];self.search=[]
                for q in self.data:
                    self.filters.append(classes(q))
                    tag,act,_=event(q)
                    values=[str(q['frame']),q['chosen'],label_for(act,self.cn,self.caption)]
                    for b in q['bids']:
                        values.extend([b.get('offer',''),name_for(b,self.cn,self.caption),reason(b),b.get('action','')])
                    self.search.append(' '.join(values).casefold())
                self.status.set('核对回读中…' if verify else '本次快照  ·  重新读取可更新')
                self.busy=verify;self.apply()
                if self.live and self.first_open:self.last()
                self.first_open=False
            elif kind=='proof':
                self.confirmed=True;self.lookup=data;self.busy=False
                yes=sum(q['confirmed']=='yes'for q in data.values())
                self.status.set(f'{len(data):,} 次请求  ·  {yes:,} 次匹配回读')
                self.apply()
        if self.busy:self.line=self.win.after(100,self.drain)
    def apply(self,*_):
        if self.pending is not None:self.win.after_cancel(self.pending)
        self.pending=None
        current=self.selected;chosen=self.kind.get();mode=self.filter.get()
        words=self.find.get().lower().strip().replace(',','').split()
        items=self.timeline;items.delete(*items.get_children())
        for i,q in enumerate(self.data):
            tag,act,b=event(q)
            if chosen not in self.filters[i]:continue
            if mode in ('已发出','未获确认')and tag!='act':continue
            if mode=='仅计划' and tag=='act':continue
            row=self.lookup.get((q['frame'],act))
            if mode=='未获确认' and (not row or row.get('confirmed')not in ('','unconfirmed')):continue
            if any(w not in self.search[i] for w in words):continue
            status=CHECK.get(row['confirmed'],'—')if row else '请求' if tag=='act' else '计划'
            text=label_for(act,self.cn,self.caption)
            category='no' if status=='未确认' else 'low' if status=='计划' else 'cost' if b.get('price',0)>0 else 'good' if status=='已回读' else ''
            items.insert('','end',iid=str(i),values=(q['room'],f"{q['frame']:,}",text,status),tags=(category,))
        ids=items.get_children();self.tally.set(f'{len(ids):,} / {len(self.data):,} 条')
        if ids:
            key=str(current)if str(current)in ids else ids[0]
            self.goto(key)
        else:
            self.focus.set('没有符合筛选条件的记录');self.stats.set('');self.coin.set('')
            self.bids.delete(*self.bids.get_children());self.selected=None
            self.fill([('可尝试切换范围或清空搜索。完成结算后可以核对回读。','note')])
    def goto(self,key):
        self.timeline.selection_set(key);self.timeline.focus(key);self.timeline.see(key)
        self.select()
    def step(self,delta):
        ids=self.timeline.get_children()
        if not ids:return
        at=ids.index(str(self.selected)) if str(self.selected)in ids else 0
        self.goto(ids[max(0,min(len(ids)-1,at+delta))])
    def last(self):
        keys=self.timeline.get_children()
        if keys:self.goto(keys[-1])
    def select(self,*_):
        idx=self.timeline.selection()
        if not idx:return
        self.selected=int(idx[0]);q=self.data[self.selected]
        tag,act,b=event(q)
        self.focus.set(('已发出' if tag=='act' else '评估')+'  ·  '+label_for(act,self.cn,self.caption))
        self.stats.set(f"第 {q['room']} 个场景    第 {q['frame']:,} 帧      {self.cn(q.get('skull'))}  +  {self.cn(q.get('backup'))}")
        self.coin.set(f"生命 {q.get('hp',0):.0f} / {q.get('maxHp',0):.0f}     金币 {q.get('gold',0):,}     骨粉 {q.get('bones',0)}     魔石 {q.get('quartz',0):,}")
        self.bids.delete(*self.bids.get_children())
        selected=None;locate=None;query=self.find.get().strip().casefold()
        for i,v in enumerate(q.get('bids',[])):
            name=name_for(v,self.cn,self.caption)
            value=v['value']-v.get('travel',0)
            if act==v['action'] and selected is None:selected=str(i)
            if self.kind.get()=='永久解锁' and v.get('currency')=='DarkQuartz' and (v.get('offer')or '').startswith('Item|') and locate is None:locate=str(i)
            if query and query in ' '.join((name,v.get('offer')or '',v['action'])).casefold():locate=str(i)
            current=act==v['action']
            self.bids.insert('','end',iid=str(i),values=(('●  ' if current else '')+name,round(value,1),charge(v),reason(v)),tags=('good' if current else 'low' if v['value']<0 else 'cost' if v.get('price',0)>0 else '',))
        chosen=locate or selected
        if chosen is None and self.bids.get_children():chosen=self.bids.get_children()[0]
        if chosen is not None:
            self.bids.selection_set(chosen);self.bids.focus(chosen);self.bids.see(chosen)
        self.show()
    def fill(self,lines):
        w=self.explain;w.configure(state='normal');w.delete('1.0','end')
        for text,tag in lines:w.insert('end',text+'\n',tag)
        w.configure(state='disabled');w.yview_moveto(0)
    def show(self,*_):
        if self.selected is None or self.selected>=len(self.data):return
        q=self.data[self.selected];tag,act,choice=event(q)
        proof=self.lookup.get((q['frame'],act));picked=self.bids.selection()
        lines=[];cn=self.cn
        if tag=='act':
            summary=receipt_text(proof,cn)if proof else '结算后可核对这次请求。'
            lines.append(('操作回读    '+summary,'heading'))
        else:lines.append(('这是候选评估。确认按键和付款另行记录。','note'))
        if picked and int(picked[0])<len(q['bids']):
            b=q['bids'][int(picked[0])]
            lines.append((name_for(b,cn,self.caption)+'    ·    '+reason(b),'heading'))
            notes_now=notes(b,cn)
            lines.extend([(t,'')for t in notes_now])
            price=charge(b);score=b.get('value',0);detour=b.get('travel',0)
            values=[f'标价 {price}',f'基础分 {score:.1f}']
            if detour:values.append(f'绕路扣 {detour:.1f}')
            if b.get('marginal'):values.append(f"增益 {b['marginal']:+.1f}")
            if b.get('empirical'):values.append(f"实测修正 {b['empirical']:+.1f}")
            if q.get('foodReserve'):values.append(f"预留餐费 {q['foodReserve']} 金币")
            lines.append(('    '.join(values),'note'))
            extra=b.get('extra')
            if extra and not notes_now and extra!=b.get('action') and ' ' in extra:lines.append(('原始记录    '+extra,'note'))
            if b.get('offer') and not b['offer'].startswith('Inscription|'):lines.append(('候选标识    '+b['offer'],'note'))
        elif tag=='act':lines.append(('这次交互没有可比较的报价。','note'))
        if q.get('slots'):
            bag=[cn(z.split('|')[0])for z in q['slots'] if z]
            if bag:lines.append(('操作前背包    '+'、'.join(bag),''))
        powers=[cn(a.partition('/')[0])+' '+a.partition('/')[2]for a in q.get('upgrades',[])or [] if a]
        if powers:lines.append(('黑暗技能    '+'、'.join(powers),'note'))
        self.fill(lines)

