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
        *([['游戏秒/现实秒',*both('logic',lambda n:f'{n:.2f}×')]]if 'logic'in a['a']else[]),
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
              f'<main>{"".join(self.parts)}{appendix}</main><footer>原引擎实测 · Windows 11 · Ryzen 9 8945HX · 结果只适用于本机已测配置。'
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
    page.section('运行保护与失败记录',f'<p>合计准入 {costs["admitted"]:,} 个客户端，正常退出 {costs["clean_exits"]:,} 个。完整记录的任务共 {costs["measured_frames"]:,} 个输入，计入失败成本后累计运行 {costs["submitted_hours"]:.2f} 任务小时。游戏进程 CPU 时间下界为 {costs["cpu_hours_lower"]:.2f} 小时。</p>'+
       tb(['系统余量','运行期间采样最低值'],[[k,f"{low[x]/1024:.2f} GiB"]for k,x in [('物理内存','physical_free'),('提交额度','virtual_available'),('系统盘','system_disk'),('整卡显存','gpu_free')]])+
       f'<p class="caption">最高单进程私有峰值 {high["peak_private"]:.1f} MiB。采样有间隔，不能排除瞬时波动。未完成的尝试保留编号 {esc("、".join(costs["failed"])or"无")}。</p>')
    return page

def interventions(page):
    record=page.get('核验/reset-intervals.json')['outcome']
    rows=[]
    for name,label in [('castle','普通'),('mirror','魔镜 10')]:
        for k,where in [('none','无'),('managed','仅游戏'),('policy','仅控制器'),('both','两者')]:
            x=record[name+'/'+k]
            rows.append([label,where,f"{x['cold']:,}",*[f"{v:,}"if v is not None else '未达'for v in x['hot']],
                            f"{x['shift']:+,.1f}"if x['shift']is not None else '未达',f"{x['rejections']:,}"])
    page.section('热重置后的入口等待',tb(['场景','延续时间','首段','重置一','重置二','平均偏移','计时拒绝'],rows)+
                 '<p class="caption">前三列数值为首次进入房间 3 的输入序号，拒绝次数合并两次热重置。每个条件只有一个进程。控制器保留了上次交互的时间戳，不能在重置时把它读取的时钟拨回原点。</p>')
    x=page.get('核验/variable_periods01.json')['samples'].values()
    total=sum(r['intervals']for r in x)
    physical=sum(r['models']['reported_next']['measured']for r in x)
    unit=sum(r['unit_rate_assumption_errors']for r in x)
    old=sum(r['models']['reported_current']['changed']['total']for r in x)
    new=sum(r['models']['reported_next']['changed']['total']for r in x)
    gate=page.get('核验/branch_pairs01.json')['non_reference']
    labels={'tree':'树人','combat':'普通战斗'}
    page.section('物理步数与分支恢复',f'<p>{total:,} 个区间内实际发生 {physical:,} 次固定更新。假定每次输入一步会错 {unit:,} 次。采用区间开头的固定周期会错 {old:,} 次，使用末尾周期离线复算错 {new:,} 次。这项复算需要区间末读数，不能预测未知未来。</p>'+
       tb(['执行方式','场景','获准 / 请求','至决定秒','重置秒','实际后续输入'],[
         ['进程内'if v['process']=='warm'else '新进程',labels[v['case']],f"{v['accepted']} / {v['n']}",
          f"{v['median_to_release_or_refusal']:.2f}",f"{v['median_reset']:.2f}",f"{v['suffixes']:,}"]for v in gate])+
       '<p class="caption">分支从已重放的前缀恢复，逐时刻核对输入、随机状态和可见字段后才放行。时间为中位数。普通房间这组未能恢复相同前缀。仍未获得任意时刻的进程克隆。</p>')

def limited_parallel(page,tag):
    services=page.get('核验/'+tag+'/services.json')
    denied=page.get('核验/'+tag+'/admissions.json')['rows']
    baseline=next(q['effective_active_hz']for q in services if q['slots']==1)
    rows=[]
    for q in services:
        n=q['slots']
        speed=q['effective_active_hz']
        rows.append([str(n),f"{q['controlled_inputs']:,}",f"{speed:,.1f}",f"{q['inclusive_hz']:,.1f}",
                     f"{speed/(baseline*n):.1%}",f"{q['active_cpu_10k']:.2f}",f"{q['resources']['sum_private_peak_observed']:,.0f}"])
    refusals=[item for group in denied.values()for item in group.get('declined',[])]
    missed=sum(v.get('forecast_pressure',0)for v in denied.values())
    caption=f'已启动组有 {missed} 次采样无法继续保有全部未来预约。'
    for v in refusals:caption+=f"某次准入需要 {v['requirement']:,} MiB 提交余量，实测只有 {v['commit']:,} MiB。"
    page.section('双路短回放的实际边界',tb(['路数','输入数','合计输入/秒','含启停输入/秒','扩展效率','万输入 CPU 秒','合计私有 MiB'],rows)+
       '<p class="caption">同一树人战，连续四段固定输入。合计速率按实际共同经历的时间含热重置计算，内存为同时采样峰值。'+esc(caption)+'未完成原定交错次序，不能据此批准长局并行。</p>')

def time_flags(page,tag):
    states=page.get('核验/'+tag+'/keys.json')['summary']
    overview=page.get('核验/'+tag+'_double.json')['by_mode']
    rows=[]
    for name,group in overview.items():
        rows.append(['延续'if name=='continuous'else '回到当前进程时间',f"{group['inputs']:,}",group.get('across',0),
            group.get('across_negative',0),group.get('double_after_rollback',0),group.get('within_errors',0)])
    page.section('原生输入事件如何核验',
       f"<p>同一观测批次共 {states['n']:,} 个输入。相邻按住位不能解释 {states['raw_discrepancies']:,} 个时刻的按下或松开事件。直接读取输入库的清空标志和历史状态后，仍有 {states['unresolved']:,} 个时刻不能解释。</p>"+
       tb(['非缩放时间','实测输入','可配对的首次按键','时间倒退','倒退后标为双击','段内预测错误'],rows)+
       '<p class="caption">表格只统计在此前片段出现过的同一个键。按键被标为双击与角色执行某项动作是不同事件。未采集输入清理位的旧记录不会自动改为合格。</p>')

def additional_training(page,tag):
    d=page.get('核验/'+tag+'/totals.json')['arms']
    labels=['参照同步','候选同步','候选异步']
    rows=[]
    for i,s in enumerate(labels):
        q=d[str(i)]
        rows.append([s,f"{q['inputs']:,}",f"{q['eligible']:,}",q['updates'],f"{q['seconds']:.2f}",f"{q['inputs_per_second']:,.1f}",f"{q['samples_per_second']:.1f}"])
    return tb(['消费方式','真实输入','合格样本','更新次数','合计秒','输入/秒','样本/秒'],rows)

def continuous(page,tag):
    safe=page.get('核验/'+tag+'/endurance.json')
    s=page.get('核验/'+tag+'/services.json')[0]
    series=safe['series']
    host=safe['host']
    slope=next(iter(host['window'].values()))
    def span(v):return '长度不足'if v is None else f"{v:+.2f} MiB/分钟"
    def fmt(v):return '缺记录'if v is None else f'{v:,.1f}'
    entries=[]
    for j,r in enumerate(series):
        peak=slope['per_minute_peaks'][j]if j<len(slope['per_minute_peaks'])else None
        entries.append([r['minute'],f"{r['seconds']:.1f}",f"{r['inputs']:,}",fmt(r['rate']),fmt(peak)])
    rate=safe['full_minute_rate']
    s0=f"<p>同一进程运行 {s['wall_active']/60:.1f} 分钟，实测 {s['controlled_inputs']:,} 次输入，{s['fixed_steps']:,} 次固定更新，{s['callback_count']:,} 次帧末回调。完整分钟的输入速率中位数为 {rate['median']:,.1f} 次/秒。监测最大间隔 {host['gaps_s']['maximum']:.3f} 秒。</p>"
    s0+=f"<p>进程私有内存的稳健趋势为 {span(slope['after_warmup_mib_min'])}，最后十二个完整分钟为 {span(slope['tail_mib_min'])}。增长趋势只描述观测范围，不能外推无故障时长。</p>"
    s0+=detail('按分钟查看吞吐和内存',tb(['相对分钟','计量秒','实际输入','输入/秒','私有峰值 MiB'],entries)+
        '<p class="caption">输入和资源分别使用采样期与监督期起点。两者的同序号分钟有起点差，不用它们计算瞬时相关性。最后不足一分钟的区间按实际时长计算。</p>')
    page.section('持续运行的资源趋势',s0)

def selective_wait(page,label):
    data=page.get('核验/'+label+'/audit.json')
    ratios=data['result']['ratios']['map_load']
    sd=data['result']['excess']['map_load']['state']
    rows=[]
    for key,name in [('speed','输入/秒'),('game_speed','游戏秒/现实秒'),('inclusive','含启停输入/秒'),('p99','P99'),('private','进程私有峰值')]:
        q=ratios[key];lo,hi=q['interval'];rows.append([name,pct(q['estimate']-1),pct(lo-1)+' 至 '+pct(hi-1),str(q['gt1'])+' / '+str(q['n'])])
    page.section('只在地图未就绪时限速的独立复验',tb(['测量项','配对变化','95% 区间','数值增加的起点'],rows)+
        f'<p class="caption">相对于加载协程全程限速，核心投影的额外分歧为 {100*sd["mean"]:+.2f} 个百分点。每个新起点两次重复三种节奏。仅对这六个起点的固定输入有效，速度提升不能抵消事件时序分歧。</p>')

def extras(page,args):
    if args.reset_study:interventions(page)
    if args.partial_cohort:limited_parallel(page,args.partial_cohort)
    if args.key_study:time_flags(page,args.key_study)
    if args.cadence:selective_wait(page,args.cadence)
    if args.soak:continuous(page,args.soak)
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
        totals=additional_training(page,args.learner[0])if len(args.learner)==1 and (page.root/'核验'/args.learner[0]/'totals.json').exists()else''
        page.section('含临时参数更新的流水线',totals+detail('查看各个进程的实际样本',tb(['实机样本','消费方式','输入','合格样本','更新批次','输入/秒','样本/秒'],rows))+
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
    ap.add_argument('--reset-study',action='store_true')
    for opt in ('partial-cohort','key-study','cadence','soak'):ap.add_argument('--'+opt)
    ap.add_argument('--study',nargs=2,action='append',default=[])
    for option in ('focus','cost','layers','exposure'):ap.add_argument('--'+option)
    for option in ('scale','service','learner'):ap.add_argument('--'+option,nargs='+',default=[])
    ap.add_argument('--title',default='《小骨》原版引擎的性能与保真')
    ap.add_argument('--stamp',default='首轮复验 · Windows 11')
    ap.add_argument('--primary',default='比较 Unity 默认 31 个与 1 个作业线程，其他测量条件相同。')
    ap.add_argument('--scope',default='使用原版引擎和独立实验副本，在相同按键下测量执行速度和状态差异。这里只统计工程片段，没有启动正式胜率评测。')
    build(ap.parse_args())
