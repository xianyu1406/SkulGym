"""Native advisory window. Applying a solution copies only the 12 level fields."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk
from point_plan import catalogue,default_value,allocate,total,objective,frontier,pick
from pilot.config import CAPS,TRAITS,witch_levels
from pilot.options import STYLES
from pilot.wallet import read_wallet

class TalentDesk:
    def __init__(self,app,data=None):
        from desktop import label,entry,panel,button,check,BG,MINT,MUTED,GOLD,FG,HOT,FIELD,CHOICES
        self.app=app
        self.data=data if data is not None else catalogue()
        self.cache={};self.solution=None
        w=self.win=tk.Toplevel(app.root)
        w.title('按魔石试算天赋');w.configure(bg=BG);w.geometry('850x722');w.minsize(760,650)
        self.status=tk.StringVar(w);self.summary=tk.StringVar(w);self.exposure=tk.StringVar(w)
        self.budget=tk.StringVar(w,'0');self.hold=tk.StringVar(w,'0')
        self.resume=tk.BooleanVar(w,False);self.adjust=tk.BooleanVar(w,True)
        self.job=None;self.closed=False
        self.current=tuple(int(v.get())for v in app.traitVars)
        self.dm=app.difficulty();self.style=app.selected_style()
        top=panel(w,BG);top.pack(fill='x',padx=23,pady=(14,10))
        label(top,'按魔石试算天赋',MINT,16,True).pack(side='left')
        label(top,CHOICES[self.dm+1]+'   /   '+STYLES[self.style],GOLD,11,True).pack(side='right')
        fields=panel(w);fields.pack(fill='x',padx=17)
        line=panel(fields);line.pack(fill='x',padx=14,pady=(10,5))
        label(line,'可用魔石',MUTED,10).pack(side='left')
        self.amount=entry(line,self.budget,10);self.amount.pack(side='left',padx=(7,16),ipady=4)
        label(line,'至少预留',MUTED,10).pack(side='left')
        self.res=entry(line,self.hold,8);self.res.pack(side='left',padx=7,ipady=4)
        self.fetch_button=button(line,'读取 AI 余额',self.load_wallet);self.fetch_button.pack(side='right')
        button(line,'全部满级要多少',self.fill).pack(side='right',padx=6)
        line=panel(fields);line.pack(fill='x',padx=10,pady=(0,5))
        check(line,'沿用当前设定的等级',self.resume,self.update).pack(side='left')
        check(line,'参考实战中的使用频率',self.adjust,self.update).pack(side='left',padx=12)
        label(w,fg=FG,size=10,bold=True,textvariable=self.summary).pack(fill='x',padx=22,pady=(11,5))
        body=panel(w);body.pack(fill='both',expand=True,padx=17,pady=5)
        self.tree=t=ttk.Treeview(body,columns=('family','name','effect','start','final','increase','cost'),show='headings',height=10,selectmode='browse')
        bar=ttk.Scrollbar(body,orient='vertical',command=t.yview);t.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y');t.pack(side='left',fill='both',expand=True)
        for key,name,width in [('family','分支',65),('name','天赋',114),('effect','效果',158),('start','起始',58),('final','建议',70),('increase','新增',60),('cost','本次费用',105)]:
            numeric=key in ('start','final','increase','cost')
            t.heading(key,text=name,anchor='center' if numeric else 'w')
            t.column(key,width=width,minwidth=48,stretch=key in ('name','effect'),anchor='center' if numeric else 'w')
        t.tag_configure('up',foreground=MINT)
        t.tag_configure('same',foreground=MUTED)
        t.bind('<<TreeviewSelect>>',self.details)
        self.status_widget=label(w,fg=GOLD,size=10,textvariable=self.status,wraplength=704,justify='left')
        self.status_widget.pack(fill='x',padx=22,pady=(7,3))
        label(w,fg=MUTED,size=9,justify='left',textvariable=self.exposure,wraplength=705).pack(fill='x',padx=22,pady=(0,7))
        bottom=panel(w,BG);bottom.pack(fill='x',padx=20,pady=(0,13))
        self.apply_button=button(bottom,'采用这 12 项等级',self.commit,True);self.apply_button.pack(side='right')
        button(bottom,'关闭',self.close).pack(side='right',padx=9)
        label(bottom,'仅填写开局设置，不扣魔石，不改游戏存档。',FG,9).pack(side='left')
        self.budget.trace_add('write',self.queue);self.hold.trace_add('write',self.queue)
        w.protocol('WM_DELETE_WINDOW',self.close);w.bind('<Escape>',lambda e:self.close())
        self.load_wallet()
    def load_wallet(self):
        try:
            x=read_wallet(self.app.profile.get())
            self.budget.set(str(x['darkQuartz']))
        except (ValueError,KeyError,OSError):
            self.status.set('没有可用的档案余额，请手动输入。')
        self.update()
    def base(self):return self.current if self.resume.get() else (0,)*12
    def fill(self):
        try:
            start=total(self.data['costs'],self.base());hold=max(0,int(self.hold.get()))
        except (TypeError,ValueError):
            self.status.set('请先检查预留金额。');return
        self.budget.set(str(total(self.data['costs'],CAPS)-start+hold))
        self.update()
    def queue(self,*_):
        self.solution=None;self.apply_button.configure(state='disabled')
        if self.job is not None:self.win.after_cancel(self.job)
        self.job=self.win.after(170,self.update)
    def update(self,*_):
        if self.job is not None:self.win.after_cancel(self.job)
        self.job=None;self.solution=None;self.apply_button.configure(state='disabled')
        old=self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        try:
            budget=int(self.budget.get());keep=int(self.hold.get())
            if not (0<=keep<=budget<=999999999):
                raise ValueError('输入非负整数，至少预留的数量不能超过可用魔石。')
            key=(self.base(),self.adjust.get())
            if key not in self.cache:
                gains,support=objective(self.data,self.dm,self.style,self.adjust.get())
                self.cache[key]=(frontier(self.data['costs'],gains,self.base()),support)
            bundle,group=self.cache[key]
            best,gap=pick(bundle,budget,keep)
        except (TypeError,ValueError)as exc:
            self.summary.set('预算或起始等级不符合条件')
            self.status.set(str(exc) if 'invalid literal'not in str(exc) else '请填写整数金额。')
            self.exposure.set('从零开始时会自动安排前置天赋。同一分支点下一项需先点前一项。')
            return
        self.solution=best
        first=None
        for i,(item,before,now,rates) in enumerate(zip(TRAITS,self.base(),best.levels,self.data['costs'],strict=True)):
            cost=sum(rates[before:now])
            self.tree.insert('','end',iid=str(i),values=(item.group,item.label,item.effect,before,f'{now} / {item.maximum}',('+'+str(now-before)if now>before else '—'),f'{cost:,}'),tags=('up'if now>before else 'same',))
            if first is None and now>before:first=i
        self.summary.set(f'建议投入 {best.spent:,} 魔石     剩余 {budget-best.spent:,}     总等级 {sum(best.levels)} / 72'+(f'     距下一档方案差 {gap:,} 魔石'if gap else '     已满级'))
        sel=old[0] if old else str(first if first is not None else 0)
        self.tree.selection_set(sel);self.tree.focus(sel);self.tree.see(sel)
        m=group.get('groups',0)
        use=f'参考 {m} 组实战样本，少样本时向相近模式平均值收缩。'if m else '这个倾向没有足够的独立样本，采用相近模式的使用频率。'
        if not self.adjust.get():use='仅参考主面板相同风格的升级偏好。'
        self.exposure.set('同一分支点下一项需要先点前一项。'+use+'按可用余额比较全部可行组合，建议分不代表胜率。')
        self.details();self.apply_button.configure(state='normal')
    def details(self,*_):
        choice=self.tree.selection()
        if self.solution is None or not choice:return
        i=int(choice[0]);a=self.base()[i];b=self.solution.levels[i];cost=self.data['costs'][i]
        price='、'.join(str(x)for x in cost[a:b])
        message=f'{TRAITS[i].label}    '+(f'此次逐级费用为 {price}。' if price else '此次保持原等级。')
        if b<len(cost):message+=f' 升至 {b+1} 级需 {cost[b]:,} 魔石。'
        self.status.set(message)
    def commit(self):
        if self.solution is None:return
        self.app.levels(self.solution.levels)
        self.app.level_budget.set(str(sum(self.solution.levels)))
        self.app.status.set(f'已填入 {sum(self.solution.levels)} 级天赋。费用为预算试算，未扣除余额。')
        self.close()
    def close(self):
        if self.closed:return
        self.closed=True
        if self.job is not None:self.win.after_cancel(self.job)
        self.win.destroy()

