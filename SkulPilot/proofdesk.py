"""Nonblocking, offline evidence viewer. A worker only reads the archive passed by the user."""
from __future__ import annotations
import queue,threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog
from verify import archive

class Cancelled(Exception):
    pass

def check(source,events,stop,chosen=()):
    def progress(done,total,name):
        if stop.is_set():raise Cancelled()
        events.put(('progress',done,total,name))
    def emit(line,**kw):
        if stop.is_set():raise Cancelled()
        events.put(('line',str(line)))
    try:
        checked=archive(source,chosen,emit=emit,progress=progress)
        events.put(('done',len(checked),sum(int(not r['valid'])for r in checked.values())))
    except Cancelled:events.put(('stop',))
    except Exception as e:events.put(('error',str(e) or type(e).__name__))

class ProofDesk:
    def __init__(self,parent,filename=None):
        bg='#10151e';pane='#18212e';ink='#eaf1ef';hint='#b1c3cc';mint='#68e0bd'
        f='Microsoft YaHei UI'
        top=self.top=tk.Toplevel(parent)
        top.title('小骨 AI  ·  离线核验')
        top.geometry('835x540');top.minsize(620,380);top.configure(bg=bg)
        self.file=Path(filename) if filename else Path(__file__).resolve().parent.parent/'实战证据.zip'
        self.busy=False;self.events=queue.SimpleQueue();self.stop=threading.Event()
        self.status=tk.StringVar(top,'选择随包提供的实战证据。无需解压，无需启动游戏。')
        self.title=tk.StringVar(top,self.file.name if self.file.exists() else '请选择实战证据.zip')
        def label(text=None,var=None,fg=ink,bold=False,size=10):
            return tk.Label(top,text=text,textvariable=var,fg=fg,bg=bg,anchor='w',justify='left',font=(f,size,'bold'if bold else 'normal'))
        label(var=self.title,bold=True,size=15).pack(fill='x',padx=18,pady=(16,5))
        label(var=self.status,fg=mint).pack(fill='x',padx=18,pady=3)
        self.bar=ttk.Progressbar(top,mode='determinate',maximum=1,value=0)
        self.bar.pack(fill='x',padx=18,pady=8)
        body=tk.Frame(top,bg=pane);body.pack(fill='both',expand=True,padx=18)
        text=self.log=tk.Text(body,wrap='word',font=(f,10),fg=ink,bg=pane,relief='flat',padx=10,pady=9,spacing1=4,spacing3=2,
                         height=8,borderwidth=0,highlightthickness=0,state='disabled')
        scroll=ttk.Scrollbar(body,command=text.yview);scroll.pack(side='right',fill='y')
        text.configure(yscrollcommand=scroll.set);text.pack(fill='both',expand=True)
        text.tag_configure('reject',foreground='#ffd092');text.tag_configure('bad',foreground='#ff9183')
        label('仅按原记录核对。缺回执的试次仍不计胜场，开发样本不合并推算胜率。',fg=hint,size=9).pack(fill='x',padx=18,pady=(9,3))
        actions=tk.Frame(top,bg=bg);actions.pack(fill='x',padx=18,pady=(5,15))
        def btn(name,call,hot=False):
            return tk.Button(actions,command=call,text=name,bg=mint if hot else pane,fg=bg if hot else ink,
                padx=12,pady=6,relief='flat',cursor='hand2',font=(f,10),activebackground='#ffe1ac',disabledforeground='#6d8292')
        self.start=btn('开始核验',self.begin,True);self.start.pack(side='right')
        self.open=btn('选择文件',self.pick);self.open.pack(side='left')
        self.halt=btn('停止核验',self.cancel);self.halt.pack(side='left',padx=8);self.halt['state']='disabled'
        top.bind('<Destroy>',self.ending,add='+')
        self.write('核对起点、动作、稀疏观测、首领顺序、魔镜结算、档案与固定批次登记。\n只读取本地材料，不会执行压缩包里的控制器。')
    def ending(self,event):
        if event.widget==self.top:self.stop.set()
    def write(self,line,tag=''):
        self.log.configure(state='normal');self.log.insert('end',line+'\n',tag);self.log.see('end');self.log.configure(state='disabled')
    def pick(self):
        file=filedialog.askopenfilename(parent=self.top,title='选择实战证据压缩包',filetypes=[('实战证据','*.zip')])
        if file:
            self.file=Path(file);self.title.set(self.file.name);self.status.set('已选择文件。点击开始核验。')
        return bool(file)
    def begin(self):
        if self.busy:return
        if not self.file.is_file() and not self.pick():return
        self.busy=True;self.stop.clear();self.bar['value']=0
        self.open['state']=self.start['state']='disabled';self.halt['state']='normal'
        self.log.configure(state='normal');self.log.delete('1.0','end');self.log.configure(state='disabled')
        self.status.set('正在读取压缩包。可关闭本窗口停止核验。')
        threading.Thread(target=check,args=(self.file,self.events,self.stop),name='SkulEvidence',daemon=False).start()
        self.top.after(100,self.tick)
    def cancel(self):
        if self.busy:self.stop.set();self.halt['state']='disabled';self.status.set('正在结束当前对局的检查…')
    def tick(self):
        while True:
            try:row=self.events.get_nowait()
            except queue.Empty:break
            key=row[0]
            if key=='progress':
                _,n,total,tag=row;self.bar.configure(value=n,maximum=max(1,total))
                if not self.stop.is_set():self.status.set(f'已核对 {n} / {total}    {tag}')
            elif key=='line':self.write(row[1],'reject' if '未通过' in row[1] or '未达到' in row[1] else '')
            else:
                self.busy=False;self.open['state']=self.start['state']='normal';self.halt['state']='disabled'
                if key=='done':self.status.set(f'核对完毕。共 {row[1]} 局，原始核验未通过 {row[2]} 局。')
                elif key=='stop':self.status.set('已停止本次检查，源文件保持不变。')
                elif key=='error':self.status.set('核验未完成，详见下方提示。');self.write(row[1],'bad')
        if self.busy:self.top.after(150,self.tick)

