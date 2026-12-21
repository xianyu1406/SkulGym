"""Rebuild a crossed training-data ablation. Input need not be from a game.
Training draws and validation episodes are the crossed units, never frames.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
import math,json,sys,gzip,hashlib,csv
import numpy as np
from training_order import effects
load=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def check(x,t):
    if not x:raise ValueError(t)
def write(path,data,enc='utf8'):
    if path.exists():check(path.read_bytes()==data.encode(enc),'output differs: '+path.name)
    else:path.write_bytes(data.encode(enc))
def sign_test(d):
    nonzero=int((d!=0).sum());better=int((d<0).sum())
    small=min(better,nonzero-better)
    return dict(beneficial=better,ties=len(d)-nonzero,
        p=min(1,2*sum(math.comb(nonzero,k)for k in range(small+1))/2**nonzero))
def summarize(x,draws=10000,seed=381719):
    x=np.asarray(x,dtype='f8')
    check(x.ndim==2 and min(x.shape)>=2 and np.isfinite(x).all(),'crossed observations')
    R,N=x.shape;rng=np.random.default_rng(seed)
    def counts(n):
        vals=rng.integers(0,n,size=(draws,n))
        return np.column_stack([(vals==i).sum(1)/n for i in range(n)])
    def ci(v):
        v=np.sort(v)
        return [float(v[max(math.ceil(draws*q)-1,0)])for q in (.025,.975)]
    w=counts(R);v=counts(N)
    run=x.mean(1);case=x.mean(0)
    return dict(delta=float(x.mean()),training_ci=ci(w@run),conditional_ci=ci(v@case),
          crossed_ci=ci(((w@x)*v).sum(1)),train_sd=float(run.std(ddof=1)),case_sd=float(case.std(ddof=1)),
          training=run.tolist(),cases=case.tolist(),positive_cases=int((case<0).sum()),**sign_test(run))
def infer(model,x):
    obj=load(model)
    check(obj['dimensions']==[64,48,24,4],'architecture')
    v=x
    for i,size in enumerate([48,24,4]):
        w=np.array(obj['w'+str(i)],dtype='f4').reshape(size,-1)
        b=np.array(obj['b'+str(i)],dtype='f4')
        v=v@w.T+b
        if i<2:v=np.maximum(v,0)
    return 1/(1+np.exp(-np.clip(v[:,1],-27,27)))
def audit(d,forward=True):
    fit=load(d/'训练摘要.json');records=load(d/'逐项评分.json');cfg=load(d/'order_protocol.json')
    check(sha(d/'order_protocol.json')==fit['protocol']and fit['procedures']==cfg['code'],'design')
    check(sha(d/'训练摘要.json')==records['training'],'scores source')
    check(sha(d/'training_order.py')==cfg['code']['training_order'],'intervention source')
    check(sha(d/'验证输入.f32.gz')==records['validation'],'validation bytes')
    watch=cfg['roles'];runs=cfg['seeds'];N=len(records['scores']);S=len(runs)
    check(watch==list('ACPF')and len(set(runs))==S==12 and N==24,'design shape')
    book={};arms={};counts=[]
    for t in fit['selection']:
        check(t['seed']==t['init_seed']+2,'schedule seed')
        for q in t['fits']:
            check(sha(d/'训练'/q['model'])==q['digest']and q['n']==cfg['n'] and q['steps']==1017,'parameters')
        if t['sanity']:continue
        check(t['init_seed']in runs and len(t['fits'])==4 and t['moved']==t['moved_count'],'draw')
        plan={q['role']:q for q in t['fits']}
        for a,b in ('AP','CF'):
            for k in ('quiet','positive','n'):check(plan[a][k]==plan[b][k],'identities')
        check(plan['C']['quiet']==0 and plan['A']['quiet']==t['removed'],'filter')
        for a in watch:book[t['init_seed'],a]=plan[a]
        counts.append((t['removed'],t['moved']))
    check(len(book)==4*S and len(fit['fits'])==50,'model count')
    data=np.frombuffer(gzip.decompress((d/'验证输入.f32.gz').read_bytes()),dtype='<f4').reshape(-1,67)
    check(len(data)==114135 and np.isfinite(data).all()and np.isin(data[:,2],[0,1]).all(),'finite validation')
    check(len(records['models'])==len(book),'scored models')
    for q in records['models']:check(q['model_hash']==book[q['seed'],q['arm']]['digest'],'score provenance')
    table={k:{a:np.full((S,N),np.nan)for a in watch}for k in ['nll','brier','predicted']}
    maxerr=0
    for j,q in enumerate(records['scores']):
        part=data[data[:,0]==j+1]
        check(q['case']=='s%03d'%(j+1)and len(part)==q['n']and (np.diff(part[:,1])>0).all(),'episode identity')
        x=np.ascontiguousarray(part[:,3:]);y=part[:,2].astype('f8')
        check(hashlib.sha256(x.tobytes()).hexdigest()==q['x']and y.sum()==q['positive'],'validation case')
        check(len(q['metrics'])==4*S,'scoring matrix')
        for r in q['metrics']:
            i=runs.index(r['seed']);arm=r['arm']
            if forward:
                prediction=infer(d/'训练'/book[r['seed'],arm]['model'],x).astype('f8')
                nll=-np.log(np.clip(np.where(y,prediction,1-prediction),1e-7,1))
                for k,z in zip(('nll','brier','predicted'),(nll.mean(),((prediction-y)**2).mean(),prediction.mean())):
                    maxerr=max(maxerr,float(abs(z-r[k])));check(abs(z-r[k])<1.e-6,'metric parity '+k)
            for k in table:table[k][arm][i,j]=r[k]
    contrasts={k:{name:summarize(values,**cfg['resampling'])for name,values in effects(q).items()}for k,q in table.items()}
    for k,q in contrasts.items():
        check(abs(q['total']['delta']-q['contents']['delta']-q['order']['delta'])<1.e-13,'decomposition')
    avg={k:{a:float(t.mean())for a,t in q.items()}for k,q in table.items()}
    print('PASS',S,N,len(data),'recomputed',forward,'maxerr',maxerr)
    return dict(training=runs,cases=[r['case']for r in records['scores']],counts=counts,estimates=contrasts,avg=avg,
       fit_seconds=fit['wall'],score_seconds=records['wall'],cpu=fit['cpu']+records['cpu'],peak=fit['peak'],windows=len(data),n=cfg['n'])
def test():
    assert abs(sign_test(np.asarray([1.,-1.,0]))['p']-1)<1e-9
    assert abs(sign_test(np.asarray([-1.]*12))['p']-2/2**12)<1e-9
    rng=np.random.default_rng(7)
    z=rng.normal(size=(12,24))
    check(all(u==0 for u in summarize(z-z)['crossed_ci']),'null')
    x=summarize(np.repeat(z[:1,:],12,axis=0))
    assert abs(x['training_ci'][0]-x['training_ci'][1])<1e-14 and x['conditional_ci'][0]<x['conditional_ci'][1]
    x=summarize(np.repeat(z[:,:1],24,axis=1))
    assert abs(x['conditional_ci'][0]-x['conditional_ci'][1])<1e-14 and x['training_ci'][0]<x['training_ci'][1]
    print('PASS crossed units and sign tests')
def report(d,r):
    import io
    tmp=io.StringIO(newline='')
    out=csv.writer(tmp)
    out.writerow(['training_seed','episodes','sample_n','filtered','moved_slots']+[k+'_'+a for k in r['estimates']for a in r['estimates'][k]])
    for i,t in enumerate(r['training']):
        out.writerow([t,len(r['cases']),r['n'],*r['counts'][i]]+[v['training'][i]for b in r['estimates'].values()for v in b.values()])
    write(d/'每组训练的配对差.csv',tmp.getvalue(),'utf-8-sig')
    def interval(bounds):return f'{bounds[0]:+.6f} 到 {bounds[1]:+.6f}'
    def leads(x):
        a,b=x['crossed_ci']
        return '该区间包括零' if a<=0<=b else '该区间两端都小于零'if b<0 else '该区间两端都大于零'
    n0=np.mean(r['counts'],axis=0)/r['n']
    sections=['# 删除少量训练片段，为什么会改变几乎所有批次',
      '上一轮验证中，只去掉连续 600 帧没有输出的局部样本，三个初始化的平均结果在 24 个起点上都降低了预测损失。这个现象可能来自删掉了哪些行、共有样本进入了哪些批次，以及随机初始化。这里单独检验这三者。',
      '## 对照方法',
      '使用同一批 41 场历史失败轨迹，训练 12 个全新的随机种子。每个种子包含初始化、样本排名和批次打乱的随机流。每个起点配对比较四种训练过程。每次训练得到 346,956 个窗口、9 轮、1,017 次更新。用原方案的一组参数复跑 A 和 F，重建的样本摘要和权重逐字节一致。这两次只计入成本。',
      '| 训练组 | 训练内容 | 批次位置 | 如何用于比较 |\n|---|---|---|---|\n| A | 混合样本 | 原顺序 | 对照 |\n| C | 局部删除并补足样本 | 原顺序 | 只替换被删位置，保留其余样本的位置 |\n| P | 混合样本 | 筛选后排序 | 只改变训练位置，样本集合与 A 完全相同 |\n| F | 局部删除并补足样本 | 筛选后排序 | 原方案中删除后重新排序的做法，样本集合与 C 完全相同 |',
      f'平均仅替换 {n0[0]:.2%} 的样本。将抽样结果按原编号排序再使用同一随机打乱序列时，平均 {n0[1]:.3%} 的共有或替代行发生位置变化。位置变化是逐条训练记录的顺序索引变化，一部分仍可能处在同一批中。原先只比较 F 与 A 无法区分两种改变。',
      '## 验证结果',
      f"验证复用 24 个起点、{r['windows']:,} 个窗口，每个验证起点与每个训练随机种子都等权。损失越低越好。"]
    table=['| 训练组 | 平均九帧负对数似然 | Brier | 平均预测概率 |','|---|---:|---:|---:|']
    for arm in 'ACPF':table.append('| '+' | '.join([arm,*(f"{r['avg'][k][arm]:.6f}"for k in ('nll','brier','predicted'))])+' |')
    sections.append('\n'.join(table))
    terms={'contents':'内容主效应','order':'顺序主效应','total':'总体 F−A','interaction':'交互作用','fixed':'固定原位置 C−A','resorted':'新位置 F−P','placebo':'同一混合样本 P−A','clean_order':'同一筛选样本 F−C'}
    for k,title in [('nll','九帧负对数似然'),('brier','Brier')]:
        sections.append('### '+title)
        tab=['| 对照 | 平均差 | 两个维度一起重采样的 95% 区间 | 差为负的训练种子数 |','|---|---:|---:|---:|']
        for t,name in terms.items():
            x=r['estimates'][k][t]
            tab.append(f"| {name} | {x['delta']:+.6f} | {interval(x['crossed_ci'])} | {x['beneficial']}/12 |")
        sections.append('\n'.join(tab))
    primary=r['estimates']['nll']['contents'];full=r['estimates']['nll']['total']
    sections+=['## 怎么解释波动',
        f"主比较为内容效应 ((C−A)+(F−P))/2。12 组中 {primary['beneficial']} 组的负对数似然下降，{primary['ties']} 组持平。给定这批验证起点，按训练种子做双侧精确符号检验，p = {primary['p']:.5f}。检验针对效果方向的对称性。内容效应的双维重采样结果中，{leads(primary)}。原始总体对照 F−A 在 {full['beneficial']}/12 个新随机种子上有下降。",
        f"仅对验证起点重采样，固定训练结果时的 95% 区间为 {interval(primary['conditional_ci'])}。只对训练种子重采样、固定验证起点时为 {interval(primary['training_ci'])}。两者一起重采样时分别抽取 12 个训练随机种子和 24 个验证起点，取其笛卡尔积，重复 10,000 次；这里的两个维度不能合并成 288 个独立试验。",
        '数值恒等式为内容效应加顺序效应等于 F−A。交互作用为 (F−P)−(C−A)。两类效应取决于共用随机流和未匹配行按顺序配对的办法。训练随机种子的变化同时包括初值、抽样和打乱，不能全都归因于初值本身。',
        '## 复用与边界',
        '本轮问题由早期验证结果引出，验证场景已经见过。新训练种子检验的是优化过程可重复性。即使结果一致，仍需新存档、新种子或不同任务检验外部泛化。各组样本总量相同，正例比例、生命、章节和角色分布仍可能发生改变。模型不会送入运行中的整局试验，不能由此推出通关效果。',
        f"总计 48 次新拟合和 2 次复现。拟合与输入重建共用时 {r['fit_seconds']:.2f} 秒，验证 {r['score_seconds']:.2f} 秒，进程 CPU 约 {r['cpu']:.2f} 秒，峰值工作集约 {r['peak']/2**20:.1f} MiB。未新增游戏进程。",
        '在本目录运行 python -B order_report.py 可用 NumPy 从保留的验证输入和模型重新推理并核验指标。[每组训练结果](每组训练的配对差.csv)和[配对区间](效应.json)提供逐个随机种子、验证条件及差值。[通用排序代码](training_order.py)只需要等长的记录编号或允许保留的布尔向量，可用于其他游戏和任务。']
    doc='\n\n'.join(sections)+'\n'
    doc=doc.replace('；这里','。这里')
    write(d/'效应.json',json.dumps(r,ensure_ascii=False,allow_nan=False,indent=1,sort_keys=True)+'\n')
    write(d/'样本与顺序.md',doc)
    for k in ('contents','order','interaction','total'):
        x=r['estimates']['nll'][k];print(k,round(x['delta'],6),interval(x['crossed_ci']),x['beneficial'],round(x['p'],5))
if __name__=='__main__':
    test()
    d=Path(__file__).resolve().parent
    report(d,audit(d))
