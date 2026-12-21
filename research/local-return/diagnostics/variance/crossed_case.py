"""Assess the conditional uncertainty of joint training and validation draws."""
from crossed_precision import *
from math import sqrt
from pathlib import Path
import json,hashlib,sys
read=lambda f:json.loads(f.read_bytes())
def matrices(obs):
    if len({q['case']for q in obs})!=len(obs):raise ValueError('duplicate case')
    seeds=sorted({z['seed']for q in obs for z in q['metrics']})
    lookup=[]
    for case in obs:
        rows={(r['seed'],r['arm']):r for r in case['metrics']}
        if len(rows)!=len(case['metrics'])or set(rows)!=set(product(seeds,'ACPF')):raise ValueError('missing or repeated fit')
        lookup.append(rows)
    table={}
    for k in ('nll','brier'):
        for layer,fn in {'contents':lambda a,c,p,f:((c-a)+(f-p))*.5,'total':lambda a,c,p,f:f-a,
                      'order':lambda a,c,p,f:((p-a)+(f-c))*.5,'interaction':lambda a,c,p,f:f-p-c+a}.items():
            mat=[[fn(*(q[seed,f][k]for f in 'ACPF'))for q in lookup]for seed in seeds]
            s=estimate(mat);s['sensitivity']=plan(s)
            table[k+'_'+layer]=s
    return table
def run(folder):
    proof=read(folder/'复核输入.json');cost=proof['accounting']
    obs=proof['scores']
    data=matrices(obs)
    for key,x in data.items():
        if not isclose(x['mean'],proof['means'][key],rel_tol=1e-9,abs_tol=1e-12):raise ValueError('contrast changed')
    step=cost['train_cpu'];validation=cost['validation_client'];measured=cost['validation_cpu']
    intro=['# 下一批研究需要更多次训练，还是更多游戏条件',
       '这里复核先前删除局部无输出样本的实验。每一行是一组独立训练随机数，每一列是一个共用的实机验证起点。每格先在该起点内平均预测损失，再计算成对差。问题是给定这批历史训练轨迹，哪一个维度会限制估计精度。没有调整仍在运行的整局试验。',
       '## 数据和假设',
       '12 个训练随机种子乘 24 个验证起点，共有 288 个配对差。每个训练随机种子同时影响抽样、初始化和批次打乱。不能把它们分解成纯初始化波动。纵向共同使用一次实机的观测，横向共用同一套训练结果。统计时保留这两种相关性。',
       '把成对差记作 Xᵢⱼ = μ + Aᵢ + Bⱼ + Eᵢⱼ。用 R、C 表示行数和列数。A 表示训练随机数效应，B 表示评测条件效应。每格只观测一次，E 合并两者交互与其他误差。若三类成分相互独立，每类内部独立同分布且方差有限，总平均值的方差为 σ²A/R + σ²B/C + σ²E/(RC)。固定分层、不同关卡访问时长和正例稀少会限制这种近似。',
       '用 s²R 和 s²C 表示行均值和列均值的样本方差。双重中心化残差平方和除以 (R−1)(C−1) 记作 M。未截断的矩估计为 s²R−M/C、s²C−M/R 和 M。若有负数按原值保留，只有以下假想设计中才将负方差截为零。不会把负值解释成没有效应。',
       '## 从现有矩阵估计波动']
    names={'contents':'内容主效应','total':'总体 F−A','order':'顺序主效应','interaction':'交互项'}
    lines=['| 九帧损失对照 | 平均差 | 只抽训练标准误 | 只抽验证标准误 | 两维重抽标准误 | 矩估计标准误 |','|---|---:|---:|---:|---:|---:|']
    for key,desc in names.items():
        s=data['nll_'+key]
        show=lambda x:f'{sqrt(x):.6f}'if x>=0 else'无法实数开方'
        lines.append('| '+' | '.join([desc,f"{s['mean']:+.6f}",*(show(s[k])for k in ['row_only_variance','column_only_variance','product_bootstrap_variance','moment_variance'])])+' |')
    intro.append('\n'.join(lines))
    intro+=['前三种标准误由矩阵给出条件重采样分布的精确二阶矩。行列均独立按有放回抽样。两维同时抽样的条件方差为 (R−1)s²R/R² + (C−1)s²C/C² + (R−1)(C−1)M/(R²C²)。它可能放大残差。给定数据的重采样方差能精确计算，并不保证对应总体置信区间有精确覆盖率。',
       '校验脚本在 7 种小矩阵上穷举所有有序放回抽样，分别与计算公式核对。包括纯训练效应、纯条件效应、正交交互项和全部相同四种边界情况。也验证了不完整矩阵会被拒绝。',
       '## 固定训练数据的假想扩样']
    lines=['| 对照 | 当前 12×24 | 训练增至 24×24 | 验证增至 12×48 | 两者增至 24×48 |','|---|---:|---:|---:|---:|']
    for key,desc in names.items():
        s=data['nll_'+key]
        lines.append('| '+' | '.join([desc,*(f"{v['projected_se']:.6f}"for v in s['sensitivity'])])+' |')
    intro.append('\n'.join(lines))
    def reduced(key):
        s=data['nll_'+key];a,b=s['sensitivity'][1:3]
        return f"{names[key]}的估计标准误，增加训练随机种子约降 {a['reduction']:.1%}，增加验证条件约降 {b['reduction']:.1%}。"
    intro+=[reduced('total')+reduced('contents'),
       f"参考已有记录，12 次完整训练区组共 48 次拟合，拟合耗用进程 CPU 约 {step:.1f} 秒。采集 24 个验证起点合计 {validation/3600:.2f} 客户端小时，观测到的游戏进程 CPU 下界约 {measured/3600:.2f} 小时。这些是历史投入。对未来预算作估算还要计入初始化、阵亡时间、硬件、并发、复核和存储差异。",
       '这些估计适合判断某种设计可能对哪个维度更敏感。若要证明外部泛化，增加训练重复不能代替新条件。若要比较固定的两套已发布权重，估计对象又变成给定参数时的真实通关率，应将资源留给独立实机。这里没有据此追加任何训练或实验。',
       '## 方法与原始研究',
       '分别重抽行和列的思路见 Owen 的 [The pigeonhole bootstrap](https://arxiv.org/abs/0712.1111)。多因子乘积权和适用条件见 Owen 与 Eckles 的 [Bootstrapping data arrays of arbitrary order](https://arxiv.org/abs/1106.2125)。训练比较为何需要考虑多种随机来源可见 Bouthillier 等的 [Accounting for Variance in Machine Learning Benchmarks](https://arxiv.org/abs/2103.03098)。上述文献不提供本游戏的数值结论。',
       '本项为已有数据的事后敏感性分析。运行 python -B crossed_case.py 可用标准库重新构造各个配对矩阵和建议。原始成对损失、CPU 计时与资料散列保存在[复核输入](复核输入.json)，完整估计含负数和逐一删除结果，见[方差估计](方差估计.json)。']
    body='\n\n'.join(intro)+'\n'
    for name,txt in [('精度与成本.md',body),('方差估计.json',json.dumps(data,sort_keys=True,ensure_ascii=False,allow_nan=False,indent=1)+'\n')]:
        file=folder/name
        if not file.exists():file.write_text(txt,encoding='utf8',newline='\n')
        if file.read_text(encoding='utf8')!=txt:raise ValueError(name)
    print(reduced('total'),reduced('contents'),flush=True)
if __name__=='__main__':test();run(Path(__file__).resolve().parent)
