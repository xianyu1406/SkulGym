"""Generate a self-contained local research record from sealed measurement files.
No network, external fonts or executable content. Optional sections are explicit.
"""
from __future__ import annotations
import argparse,math,json,statistics,os,hashlib
from pathlib import Path
from html import escape

HERE=Path(__file__).resolve().parent
def esc(x):return escape(str(x),quote=True)
def sha(p):
    with p.open('rb')as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def pct(value):return f'{100*value:+.1f}%'
def hz(f):return f'{f:,.0f}'
def tb(cols,rows):
    head=''.join('<th scope="col">'+esc(x)+'</th>'for x in cols)
    body=''.join('<tr>'+''.join('<td>'+esc(x)+'</td>'for x in row)+'</tr>'for row in rows)
    return '<div class="scroll"><table><thead><tr>'+head+'</tr></thead><tbody>'+body+'</tbody></table></div>'
def detail(title,body):
    return f'<details><summary>{esc(title)}</summary>{body}</details>'
def metrics(study):
    if 'performance'in study:
        return {k:dict(estimate=q['geometric_ratio'],interval=q['interval'])for k,q in study['performance'].items()}
    return study['ratios']
def case_count(s):
    return s['starts']if'starts'in s else s['cases']
def before_after(s):
    return s['arm_medians']if'arm_medians'in s else s['medians']
def estimate(r):
    return 100*(r['estimate']-1),100*(r['interval'][0]-1),100*(r['interval'][1]-1)
def changes(s):
    series=[]
    for key,name,increase in [('active','持续输入速率',True),('cold','含启停速率',True),('cpu','每万输入 CPU 秒',False),
           ('p95','P95 帧间隔',False),('p99','P99 帧间隔',False),('private','私有内存峰值',False)]:
        delta,lo,hi=estimate(metrics(s)[key])
        css='gain'if (lo>0 if increase else hi<0)else'caution'if (hi<0 if increase else lo>0)else''
        series.append((name,delta,lo,hi,css))
    a=min(-10,10*math.floor(min(t[2]for t in series)/10)-5)
    b=max(10,10*math.ceil(max(t[3]for t in series)/10)+5)
    def x(n):return 100*(n-a)/(b-a)
    content=f'<figure class="effect" style="--base:{x(0):.3f}%"><div class="axis"><span>测量项</span><div class="legend"><span>{a:+.0f}%</span><b>0</b><span>{b:+.0f}%</span></div><span>相对变化</span><span>95% 区间</span></div>'
    for name,v,l,h,color in series:
        content+=f'<div class="e-row"><span>{name}</span><div class="scale {color}" aria-hidden="true" style="--mean:{x(v):.3f}%;--x:{x(l):.3f}%;--w:{x(h)-x(l):.3f}%"><i class="whisk"></i><i class="point"></i></div><strong class="{color}">{v:+.1f}%</strong><small>{l:+.1f}% 至 {h:+.1f}%</small></div>'
    return content+f'<figcaption>{case_count(s)} 个起点按组重抽 10,000 次。圆点为配对几何比的相对变化。吞吐越高越好，延迟和消耗越低越好。区间跨零的项保留不确定性。</figcaption></figure>'
def cohort_table(s):
    a=before_after(s)
    def both(k,f):return [f(v[k])for v in (a['a'],a['b'])]
    return tb(['测量项','参照组','候选组'],[
        ['持续输入/秒',*both('active',hz)],['名义倍速',*both('active',lambda n:f'{n/60:.2f}×')],
        ['含启停输入/秒',*both('cold',hz)],['平均帧间隔',*both('phase_us'if 'phase_us'in a['a']else'mean',lambda n:f'{n/1000:.3f} ms')],
        ['P95 帧间隔',*both('p95',lambda n:f'{n/1000:.3f} ms')],['P99 帧间隔',*both('p99',lambda n:f'{n/1000:.3f} ms')],
        ['CPU 秒/万输入',*both('cpu',lambda n:f'{n:.2f}')],['进程私有峰值',*both('private',lambda n:f'{n:.1f} MiB')],
        ['启动',*both('opening'if'opening'in a['a']else'init',lambda n:f'{n:.3f} s')],['重置',*both('reset',lambda n:f'{n:.3f} s')]])
def distances(s):
    source=s.get('outcomes',s.get('drift'))
    rows=[]
    for k,label in [('observable_drift','核心观测'),('random','随机状态'),('physics','物理步数'),('inventory','金币与骨粉'),
                      ('damage_scaled','累计输出距离'),('taken_scaled','累计承伤距离'),('terminal_disagreement','终止类型')]:
        m=source[k];v=m['ab_minus_within'];lo,hi=v['interval']
        rows.append([label,*[f"{m[z]['mean']:.3f}"for z in ('aa','bb','ab')],f"{v['mean']:+.3f}",f"{lo:+.3f} 至 {hi:+.3f}"])
    return tb(['分歧或距离','原组内','候选组内','跨组','额外差','95% 区间'],rows)

class Page:
    def __init__(self,root):
        self.root=root
        self.refs={};self.parts=[];self.count=0
    def get(self,p):
        path=self.root/p
        if not path.resolve().is_relative_to(self.root.resolve()):raise ValueError('report path')
        self.refs[p]=sha(path)
        return json.loads(path.read_bytes())
    def section(self,title,body):
        self.count+=1
        self.parts.append(f'<section><h2><span>{self.count:02d}</span>{esc(title)}</h2>{body}</section>')
    def render(self,title,scope,stamp):
        style=(HERE/'report.css').read_text(encoding='utf8')
        appendix=detail('输入文件与指纹',tb(['相对路径','SHA-256 前 16 位'],[(k,v[:16])for k,v in self.refs.items()]))
        return (f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
              f'<meta http-equiv="Content-Security-Policy" content="default-src &#39;none&#39;&#59; style-src &#39;unsafe-inline&#39;">'
              f'<title>{esc(title)}</title><style>{style}</style></head><body><header><div class="meta"><strong>SKULGYM　/　UNITY 2020.3</strong>'
              f'<span>{esc(stamp)}</span></div><h1>{esc(title)}</h1><p>{esc(scope)}</p></header>'
              f'<main>{"".join(self.parts)}{appendix}</main><footer>原引擎实测 · Windows 11 · Ryzen 9 8945HX · 下列结果只适用于本机已测配置。'
              '所有候选变更仍需通过相应保真验证。旧神经网络训练和正式胜率评测保持暂停。</footer></body></html>')

def assembly(args):
    demo=not args.evidence
    repo=HERE/'data';root=repo if demo else args.evidence
    page=Page(root)
    node=page.get('engineering-nodes.json' if demo else'核验/engineering-nodes.json')
    base=page.get('worker-confirmation/effects.json' if demo else'核验/confirm01/effects.json')
    studies=[('作业线程 31 → 1',base),('对象池索引',node['intervention'])]
    if not demo:
        for label,tag in args.study:studies.append((label,page.get('核验/'+tag+'/summary.json')))
    main=studies[0][1]if demo or not args.focus else page.get('核验/'+args.focus+'/summary.json')
    rate=metrics(main)['active'];n=case_count(main)
    intro=f'<p class="lead">{n} 个起点，{n*4} 次独立启动。持续输入速率的配对几何比为 <strong>{rate["estimate"]:.3f}</strong>，95% 区间 {rate["interval"][0]:.3f} 至 {rate["interval"][1]:.3f}。</p>'
    intro+='<p>'+esc(args.primary)+'</p>'+changes(main)
    intro+=detail('查看两组实测中位数',cohort_table(main)+'<p class="caption">比值按同一起点配对计算，不能由两个单列中位数直接相除。名义倍速为输入/秒除以 60。暂停与慢动作会改变实际游戏时间。</p>')
    page.section('相同输入下的速度与资源变化',intro)
    page.section('重放分歧是否超过自然波动',
        distances(main)+'<p class="caption">额外差取跨组距离减两组内部距离的平均值。缺失后缀按最大距离计入。累计输出和承伤为归一化距离。相同按键与相同终止类型都不足以证明同一世界状态。</p>')
    table=[]
    for topic,row in studies:
        v=metrics(row)
        table.append([topic,case_count(row),*[pct(v[k]['estimate']-1)for k in ('active','cold','cpu','p99','private')]])
    page.section('逐项对照',tb(['开关','起点','持续速率','含启停速率','CPU 时间','P99','私有峰值'],table)
       +'<p class="caption">各行使用自己的配对参照，不应把不同场景的增益相乘。对象池索引的 9 个起点中有 2 个在第一条输入前就出现 Unity 随机状态差异，只取另外 7 个时提升为 7.2%。</p>')
    if not demo:extras(page,args)
    hits=node['contacts']
    counts=[]
    for key in ['order01_0','order01_1','order01_3']:
        row=hits[key]
        counts.append([key[-1],', '.join(str(int(x))for x in row['pre_health']),int(sum(row['applied'])),int(row['end']-row['start'])])
    page.section('同一次命中，两个伤害口径',tb(['样本','命中前生命顺序','目标实际扣血','累计输出增量'],counts)+
       '<p class="caption">来自同一多目标攻击的匹配启动。存在溢出时两个口径可不同。没有用这些数据替换策略、训练目标或伤害结算。</p>')
    costs=node['capacity']if demo or not args.cost else page.get('成本/'+args.cost+'/summary.json')
    low=costs['low'];high=costs['high']
    page.section('运行保护与失败记录',f'<p>合计准入 {costs["admitted"]:,} 个客户端，正常退出 {costs["clean_exits"]:,} 个。合格计量共 {costs["measured_frames"]:,} 个输入，计入失败成本后累计运行 {costs["submitted_hours"]:.2f} 任务小时。游戏进程 CPU 时间下界为 {costs["cpu_hours_lower"]:.2f} 小时。</p>'+
       tb(['系统余量','运行期间采样最低值'],[[k,f"{low[x]/1024:.2f} GiB"]for k,x in [('物理内存','physical_free'),('提交额度','virtual_available'),('系统盘','system_disk'),('整卡显存','gpu_free')]])+
       f'<p class="caption">最高单进程私有峰值 {high["peak_private"]:.1f} MiB。采样有间隔，不能排除瞬时波动。未完成的尝试保留编号 {esc("、".join(costs["failed"])or"无")}。</p>')
    return page

def extras(page,args):
    if args.layers:
        data=page.get('核验/'+args.layers+'/layers.json')
        rows=[]
        for k,title in [('engine','原引擎与输入回读'),('read','加状态采集'),('plan','加策略与推理'),('full','加完整记录'),('auto','自主闭环')]:
            d=data['summary'][k]
            rows.append([title,hz(d['active']),f"{d['logical']:.2f}×",hz(d['inclusive']),f"{d['p99']/1000:.2f}"])
        page.section('不同工作量下的计量',tb(['范围','输入/秒','游戏秒/现实秒','含启停输入/秒','P99 毫秒'],rows)
            +'<p class="caption">前四组按固定带，最后一组由策略控制。所有层仍有输入回读、物理和时钟仪表。逐层数值来自不同进程，不能简单相减。游戏秒按引擎缩放时长累计。</p>')
    if args.scale:
        rows=[]
        for key in args.scale:
            z=page.get('核验/'+key+'/comparison.json')
            for r in z['rows']:
                rows.append([r['tag'],r['n'],hz(r['rate']),hz(r['inclusive']),f"{100*r['efficiency']:.1f}%",f"{100*r['overlap']:.1f}%",f"{r['peak_private_observed']/1024:.2f}"])
        page.section('多实例的有效吞吐',tb(['组别','进程','合计输入/秒','含启停输入/秒','扩展效率','全员共活','私有合计 GiB'],rows)+
              '<p class="caption">合计速率用实际完成的输入数除以第一条开始至最后一条结束的共同墙钟区间，含中间的重置与等待。扩展效率以同场景一进程为参照。私有合计为同步采样的峰值。</p>')
    if args.service:
        rows=[]
        for key in args.service:
            d=page.get('核验/'+key+'/services.json')
            for q in (d.values()if isinstance(d,dict)else d):
                rows.append([q['study'],q['episodes'],q['slots'],f"{q['wall_active']/60:.1f}",f"{q['controlled_inputs']:,}",hz(q['effective_active_hz']),f"{max(q['resources']['peak_private'].values()):.1f}"])
        page.section('长时间运行',tb(['样本','回合','进程','持续分钟','输入总数','合计输入/秒','单进程峰值 MiB'],rows))
    if args.exposure:
        phases=page.get('核验/'+args.exposure+'/exposure.json')['launches']
        names={'paced_mirror01_real':'近实时固定输入','paced_mirror01_wall':'原桥加速','phase01_mirror_observe':'虚拟时钟','phase01_mirror_load':'虚拟时钟与加载限速'}
        rows=[]
        for label,title in names.items():
            x=next(v for v in phases if v['label']==label)
            rows.append([title,x['entry'],x['pause_until_entry'],f"{x['scaled_until_entry_s']:.2f}",f"{x['control_until_entry_s']:.2f}",x['end']['skull']])
        page.section('从魔镜城堡到首张地图',tb(['模式','输入序号','此前暂停输入','游戏秒','现实秒','末尾头骨'],rows)+
             '<p class="caption">同一条录制按键。处理异步等待后入口时序接近参考，但装备和后续路径仍可能改变。这里只能评价计时链路。</p>')
    if args.learner:
        rows=[]
        for tag in args.learner:
            samples=page.get('核验/'+tag+'/updates.json')
            for q in samples:
                rows.append([q['tag'],q['mode'],q['frames'],q['eligible'],q['updates'],hz(q['controlled']),f"{q['processed']:.1f}"])
        page.section('含临时参数更新的流水线',tb(['实机样本','消费方式','输入','合格样本','更新批次','输入/秒','样本/秒'],rows)+
            '<p class="caption">包括实际采样、提取、优化器和末批排空。行为控制器始终冻结，参数更新只在内存副本上发生。未测在线部署或长期学习收敛。</p>')

def build(args):
    page=assembly(args)
    report=page.render(args.title,args.scope,args.stamp)
    output=args.destination
    if output.suffix.lower()!='.html' or output.exists()or output.absolute()!=output.resolve():raise ValueError('new local HTML output required')
    if not 1<len(report.encode('utf8'))<950000:raise ValueError('size')
    with output.open('x',encoding='utf8',newline='\n')as f:f.write(report)
    manifest=dict(data=page.refs,report=sha(output),source=sha(Path(__file__)),style=sha(HERE/'report.css'),sections=page.count)
    with output.with_suffix('.sources.json').open('x',encoding='utf8',newline='\n')as f:json.dump(manifest,f,indent=1,ensure_ascii=False,sort_keys=True)
    print('PASS offline report',len(page.refs),page.count,output.stat().st_size)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('destination',type=Path)
    ap.add_argument('--evidence',type=Path)
    ap.add_argument('--study',nargs=2,action='append',default=[])
    for option in ('focus','cost','layers','exposure'):ap.add_argument('--'+option)
    for option in ('scale','service','learner'):ap.add_argument('--'+option,nargs='+',default=[])
    ap.add_argument('--title',default='《小骨》原版引擎的性能与保真')
    ap.add_argument('--stamp',default='首轮复验 · Windows 11')
    ap.add_argument('--primary',default='比较 Unity 默认 31 个与 1 个作业线程，其他测量条件相同。')
    ap.add_argument('--scope',default='使用原版引擎和独立实验副本，在相同按键下测量执行速度和状态差异。这里只统计工程片段，没有启动正式胜率评测。')
    build(ap.parse_args())
