"""Paired analysis of the failure-data diagnostic. Pure Python, no game.
Reconstruct the per-run losses from held-out probability tables first.
"""
from pathlib import Path
import hashlib,struct,gzip,json,math,csv,sys,random
from statistics import mean,median
from collections import defaultdict
def sha(file):
    with file.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def eq(a,b):return math.isclose(a,b,abs_tol=1e-7,rel_tol=1e-6)
def require(a,s):
    if not a:raise RuntimeError(s)
def interval(x):
    if len(x)<2 or min(x)==max(x):return None
    rng=random.Random(47031)
    values=sorted(mean(rng.choices(x,k=len(x)))for _ in range(10000))
    return [values[249],values[9749]]
def reconstruct(path):
    fitted=read(path/'训练/fitted.json');view=read(path/'观察.json')
    require(view['source']==sha(path/'训练/fitted.json')and view['prediction']==sha(path/'推理.f32.gz'),'data integrity')
    require(len(fitted['models'])==12,'conditions')
    for v in fitted['models']:require(v['sha']==sha(path/'训练'/v['model']),'model hash')
    require(len(set(v['updates']for v in fitted['models']))==len(set(v['n']for v in fitted['models']))==1,'compute budget')
    seeds=sorted({q['seed']for q in fitted['models']});assert len(seeds)==3
    for seed in seeds:
        items=[q for q in fitted['models']if q['seed']==seed]
        require(len(items)==4 and len({tuple(q['initial'])for q in items})==1,'paired training')
    stride=struct.Struct('<14f');cases=defaultdict(list)
    with gzip.open(path/'推理.f32.gz','rb')as source:
        while True:
            data=source.read(stride.size)
            if not data:break
            x=stride.unpack(data);require(0<x[0]<=24 and x[1]in (0.,1.) and all(0<=a<=1 for a in x[2:]),'probabilities')
            cases['s%03d'%int(x[0])].append(x)
    require(set(cases)=={e['case']for e in view['rows']},'case key')
    compiled=defaultdict(dict);square=defaultdict(dict)
    for row in view['rows']:
        case=row['case'];y=cases[case]
        require(len(y)==row['n']and len(row['scores'])==12,'alignment')
        for j,q in enumerate(fitted['models']):
            item=row['scores'][j]
            require((item['condition'],item['init'])==(q['policy'],q['seed']),'policy')
            loss=-mean(math.log(max(1e-7,x[j+2]if x[1]else 1-x[j+2]))for x in y)
            brier=mean((x[j+2]-x[1])**2 for x in y)
            require(eq(loss,item['nll'])and eq(brier,item['brier']),'metric')
            compiled[case][q['policy'],q['seed']]=loss;square[case][q['policy'],q['seed']]=brier
    lines=[]
    for name in ('mix','drop_stall','drop_local_quiet','stall_only'):
        nll=[];mse=[];delta=[];dB=[]
        for k in sorted(cases):
            m=mean(compiled[k][name,i]for i in seeds);b=mean(square[k][name,i]for i in seeds)
            nll.append(m);mse.append(b);delta.append(m-mean(compiled[k]['mix',i]for i in seeds))
            dB.append(b-mean(square[k]['mix',i]for i in seeds))
        within=[mean(compiled[k][name,i]-compiled[k]['mix',i]for k in cases)for i in seeds]
        lines.append(dict(policy=name,n=len(cases),nll=mean(nll),brier=mean(mse),delta=mean(delta),interval=interval(delta),
            brier_delta=mean(dB),brier_interval=interval(dB),improved=sum(u<0 for u in delta),initialization_deltas=within))
    return dict(units=len(cases),observations=sum(map(len,cases.values())),n_fit=fitted['models'][0]['n'],steps=fitted['models'][0]['updates'],cpu=fitted['cpu'],seconds=fitted['elapsed'],results=lines)
def report(path,result):
    words={'mix':'按原分布抽取','drop_stall':'删掉所有停滞局','drop_local_quiet':'仅删连续 600 帧无输出段','stall_only':'只用停滞局'}
    tab=['| 拟合资料 | 平均对数损失 | 相对混合的差 | 配对 95% 区间 | Brier | 改善的验证起点 |','|---|---:|---:|---|---:|---:|']
    for item in result['results']:
        low=item['interval']
        ci='—'if low is None else f"{low[0]:+.6f} 到 {low[1]:+.6f}"
        tab.append(f"| {words[item['policy']]} | {item['nll']:.6f} | {item['delta']:+.6f} | {ci} | {item['brier']:.6f} | {item['improved'] if item['policy']!='mix'else '—'} |")
    def verdict(i):
        low,high=result['results'][i]['interval']or[-1,1]
        return '观察到误差下降'if high<0 else'观察到误差上升'if low>0 else'未能分辨出稳定的误差方向'
    claim=result['results'][1];local=result['results'][2]
    lines=['# 最终失败的轨迹能不能用来学习局部风险',
    '从训练资料审计中发现，原有 41 局都是失败记录。按是否通关筛选会丢掉全部训练数据。本诊断比较四种保留办法，重点检验删除停滞局能否在同等训练量下改善局部评价。它与主研究并行，结果不参与实机权重选择。',
    '## 取样方法',
    f"原始训练侧共 14 个种子。每种方法取 {result['n_fit']:,} 个窗口，同样的 64 输入网络从头初始化，三次不同的随机初始化配对复用，四种方法共训练 12 次，每次 {result['steps']:,} 步。每个样本只用动作前的观测预测随后 9 帧是否发生伤害。局部删除只排除同一房间具有连续历史且过去 600 帧累计输出未增加的部分。缺少连续证据的窗口仍保留。",
    '## 独立于拟合的验证结果',
    f"验证覆盖 {result['units']} 个起点，{result['observations']:,} 个预测窗口。先在每个验证起点内平均三次初始化，再对各起点等权平均。相对差为该行减混合分布。负值有利。按初始种子作 10,000 次配对重采样。",'\n'.join(tab),
    f"主比较删除所有停滞局，{verdict(1)}。三次初始化分别对应的差值为 "+'、'.join(f'{x:+.6f}'for x in claim['initialization_deltas'])+'。'+f"仅删除局部无输出段，{verdict(2)}。后者属于探索性比较。",
    '## 适用范围',
    '删除一局也会改变地图、角色、种子和生命状态的混合比例。匹配采样量、初始化和优化步数并没有消除这些差别。没有把停滞自动解释为坏标签。这里使用的是已指定的早期验证资料，另有主研究也使用这批验证资料。不能凭这个结果推断完整通关率。',
    f"离线拟合总历时 {result['seconds']:.2f} 秒，进程 CPU 时间约 {result['cpu']:.2f} 秒。未使用新增游戏局。每次初始化与各策略的原始权重保存在训练目录。可运行 python -B filter_report.py 复核概率、误差与按种子配对区间。"]
    return '\n\n'.join(lines)+'\n'
def run(path):
    v=reconstruct(path)
    for name,body in [('分组统计.json',json.dumps(v,sort_keys=True,indent=1,allow_nan=False)),('失败样本取舍.md',report(path,v))]:
        p=path/name
        if not p.exists():p.write_text(body,encoding='utf8')
        if name.endswith('.json'):
            require(len(read(p)['results'])==4,'result count')
            for a,b in zip(read(p)['results'],v['results'],strict=True):
                for k in ('brier','nll','delta','brier_delta'):require(eq(a[k],b[k]),k)
        else:require(p.read_text(encoding='utf8')==body,'render')
    print('PASS',v['units'],v['observations'],[(q['policy'],round(q['delta'],6),q['interval'])for q in v['results']])
if __name__=='__main__':run(Path(sys.argv[1])if len(sys.argv)>1 else Path(__file__).resolve().parent)
