"""Build the inspected, script-free local stage report from sealed study summaries."""
from research_report import Page,sha,esc,tb,detail,changes,cohort_table,distances,pct,HERE
from pathlib import Path
from statistics import geometric_mean,median
from collections import Counter
import argparse,datetime,hashlib,json

def sentence(s):return '<p>'+esc(s)+'</p>'
def caption(s):return '<p class="caption">'+esc(s)+'</p>'
def value(n):return f'{n:,.1f}'if n is not None else '未确认'
def ci(r):
    if r is None or not r.get('interval'):return '证据不足'
    return ' 到 '.join(pct(z-1)for z in r['interval'])
def reference(s):return f'<p class="key">{esc(s)}</p>'
def elapsed(t):
    if t is None:return '未计量'
    return f'{t/60:.1f} 分钟' if t>=60 else f'{t:.2f} 秒'
class Book(Page):
    def __init__(self,root):
        super().__init__(root)
        self.links=[]
    def add(self,key,name,body):
        if key in {x[0]for x in self.links}:raise ValueError('duplicate section')
        self.links.append((key,name));self.count+=1
        self.parts.append(f'<section id="{key}"><h2><span>{self.count:02d}</span>{esc(name)}</h2>{body}</section>')
    def render_stage(self,stamp):
        links=''.join(f'<a href="#{i}">{j+1:02d}　{esc(title)}</a>'for j,(i,title)in enumerate(self.links))
        order=dict(self.links)
        quick=''.join(f'<a href="#{key}">{title}</a>' for key,title in [('independent','比较速度'),('parallel','并行吞吐'),('events','普通结算'),('mirror','魔镜 10'),('intervention','防御冲刺'),('stream','样本更新'),('repeat','长按重放'),('recovery','内存变化'),('delta','资源边界')]if key in order)
        toc='<details class="contents" id="contents"><summary>全部章节　'+str(self.count)+'</summary><nav aria-label="章节">'+links+'</nav></details>'
        self.parts.insert(0,('<div class="quick">'+quick+'</div>'if quick else'')+toc)
        scope='在 Windows 本机的无图形私有客户端中核对输入、物理更新、交互机会、实际采样和进程生命周期。独立测试槽，行为参数冻结。'
        html=self.render('《小骨》原版引擎的性能与保真',scope,stamp)
        return html.replace('</style>',(HERE/'stage.css').read_text(encoding='utf8')+'</style>')
def open_study(b):
    s=b.get('核验/fresh_main01/summary.json');hist=b.get('核验/stock_direct01.json')['metrics']['all']['ratios']['b']
    gains=s['ratios'];check=s['drift']['observable_drift']['ab_minus_within']
    spec=sentence(f"固定输入主对照覆盖 {s['cases']} 个起点、{s['launches']} 次启动和 {s['frames']:,} 个控制时刻。普通及魔镜 0 至 10 的每个难度各有一条普通战斗、一条首领输入。两个版本都运行策略，实际按键由同一条带给出。")
    content=(f'<p class="lead">持续吞吐的配对变化为 <strong class="gain">{pct(gains["active"]["estimate"]-1)}</strong>，95% 区间为 {ci(gains["active"])}。</p>'+
        spec+changes(s)+cohort_table(s)+caption('各列是逐进程中位数，配对变化按起点内的重复先合并，再跨起点取几何均值。实际游戏秒用引擎缩放时长积分。输入数除以 60 只得到名义游戏时长。'))
    content+=detail('为什么与旧程序实际录制的对比略有不同',sentence(
       f"对照未加工程探针的原程序首次录制，后续新版重放的持续吞吐变化为 {pct(hist['active']['estimate']-1)}，含启停为 {pct(hist['cold']['estimate']-1)}。这组存在自主控制、回放、测量器和不同时期的差异，只供历史比较。"))
    b.add('main','相同按键下的单实例速度',content)
    b.add('fidelity','保真差异与原有波动',reference(
        f"主要对照的跨配置核心差异比两组内部距离的均值高 {100*check['mean']:.2f} 个百分点。没有通过完整游戏等价性验收。")+
        distances(s)+caption('表中差异按 0 到 1 计，正数表示额外差异。提前缺失的轨迹尾部计为最大差异。原版自行重复也会分叉，局部轨迹对齐不能保证任意战斗、存档和终局相同。')+
        sentence(f"同按键重放中，原组 {s['term']['a']['death']} 段死亡，候选组 {s['term']['b']['death']} 段死亡。策略没有根据重放分叉接管按键，因此不能推断在线胜率。"))
def cost_layers(b):
    baseline=b.get('核验/layerbase01/layers.json')['summary'];candidate=b.get('核验/layerfast01/layers.json')['summary']
    rows=[]
    for k,l in [('engine','引擎与必要回读'),('read','加入状态采集'),('plan','加入推理及规划'),('full','记录完整固定输入'),('auto','自主决策与记录')]:
        a=baseline[k];z=candidate[k]
        rows.append([l,value(a['active']),value(z['active']),f"{a['logical']:.2f}×",f"{z['logical']:.2f}×",f"{z['p99']/1000:.2f}"])
    f=b.get('核验/mechanism01/decomposition.json')['summary']
    detail0=tb(['干预','共同前缀速度比','启动耗时比'],[[n,f"{f[k]['common_rate_ratio']:.3f}",f"{f[k]['startup_ratio']:.3f}"]
        for k,n in [('one_worker','单个 Unity 工作线程'),('bounded_title','有界的标题时钟'),('typed_query','带抽查的分类型查询')]])
    b.add('layers','不同工作量和优化来源',tb(['工作量','原输入/秒','新输入/秒','原游戏倍速','新游戏倍速','新 P99 毫秒'],rows)+
        caption('每层取四个工程场景的中位数。前四层固定输入，最后一层是自主控制。起点相同也不保证相同经历，不能逐行相减或将最快片段当成整局性能。')+
        detail('展开 64 个独立进程的三因素对照',detail0+caption('4 个工程起点，8 种开关组合，每格两次。控制其他两个开关后分解主效应，不能视为所有场景都能得到相同增益。')))
def live(b,name,demand):
    z=b.get('核验/'+name+'.json')
    rows=[];details=[]
    for key,label in [('stock','旧版自主'),('load','全加载限速'),('map','仅地图未就绪')]:
        x=z['pooled'][key];n=x['episodes']
        rows.append([label,f"{x['n']:,}",value(x['speed']),value(x['combat_hz']),f"{x['reach']['fight_3000']}/{n}",f"{x['reach']['room_10']}/{n}",x['ends'].get('death',0)])
    for key,title in [('load_stock','全加载 / 旧版'),('map_stock','地图 / 旧版'),('map_load','地图 / 全加载')]:
        x=z['all_blocks'][key];p=x['fighting']['result']
        details.append([title,pct(x['speed']['result']['estimate']-1),pct(p['estimate']-1)if p else '出现零值',ci(p)])
    b.add('live','自主运行能得到多少战斗观察',tb(['条件','输入总量','输入/秒','战斗观察/秒','达到三千次','到达房间 10','提前死亡'],rows)+
        caption('每组同一批新起点，按实际输入总数除以各自的活跃时长之和。战斗观察需同时满足角色可操作、地图存在、非对话、处于战斗且有敌人。没有将其直接解释为奖励。')+
        detail('按起点配对的变化',tb(['比较','输入率','战斗观察率','战斗观察 95% 区间'],details)+
         caption(f"完整且无资源预留警报的起点为 {len(z['kept'])}/6。主表包含提前终止，缺失目标不补值。")))
    if not demand:return
    f=b.get('核验/'+demand+'.json');r=f['all_blocks']['by_arm'];metrics=f['all_blocks']['paired']['combat_rate']['ratio']
    rows=[]
    for k,n in [('map','观察资源状态'),('required','未就绪后按需等待')]:
        q=r[k]
        rows.append([n,value(q['controls_hz']),value(q['combat_hz']),f"{q['extra_s']:.2f}",q['arrivals']['room_10'],q['terminal_counts'].get('death',0)])
    b.add('closed','同一采样器的资源等待对照',tb(['相同观测程序','输入/秒','战斗观察/秒','额外等待秒','到达房间 10','提前死亡'],rows)+
        caption(('按起点配对的有效战斗观察速率变化为 '+pct(metrics['estimate']-1)+'，95% 区间 '+ci(metrics)+'。'if metrics else'存在零值，保留实际工作量。')+
                f"该组和前一组共用起点，不能重复计为独立条件。完整无警报起点 {len(f['retained'])}/6。"))
def demand_mechanism(b):
    r=b.get('核验/wait_effect25.json')['summary']['recheck'];d=b.get('核验/poll_diagnostic25/polls.json')['cases']
    rows=[];moments=[]
    labels=[('reference','近实时'),('map','仅等地图'),('required','额外等资源')]
    for k,title in labels:
        m=r[k];x=[v for v in d.values()if v['settings']==k]
        rows.append([title,f"{m['gear_exact']}/{m['gear_opportunities']}",f"{m['room3']}/{m['launches']}",value(m['inputs_per_second']),value(m['observed_enemy_hz'])])
        moments.append([title,'、'.join(str(t['queries']['8']['windows'][0]['last'])for t in x),
           '、'.join('有'if next(s for s in t['controls']if s['tick']==581)['available']else'无'for t in x),
           '、'.join(str(t['skull_change']or'未见')for t in x),'、'.join(str(t['first_room3']or'未达')for t in x)])
    b.add('demand','交互键送到了，装备就绪了吗',
        sentence('在魔镜 4 的发现样本里，第 541 号输入选择头骨，第 581 号输入请求拾取。原版异步资源在真实机器上加载。只在上一时刻观察到未就绪请求时增加一次节奏限制，保留所有逻辑和按键。')+
        tb(['发现条件','首次完成序号','拾取目标','首次换头骨','进入房间 3'],moments)+
        '<h3>其他起点的固定按键复核</h3>'+tb(['复核条件','首次头骨和时刻相符','进入房间 3','输入/秒','可见敌人输入/秒'],rows)+
        caption('新起点包括魔镜 0、7、10。魔镜 0 没有首个替换头骨事件，未计入该列。魔镜 10 近实时有一条额外预约不足。可见敌人输入不要求此刻能行动，和严格的战斗观察分开。'))
def scaling_page(b):
    x=b.get('核验/dual05/comparison.json')['rows']
    g=b.get('核验/scale_live25/comparison.json')['rows'];series=b.get('核验/scale_live25_observed.json')['groups']
    short=[]
    for k,label in [('single','单路'),('shared','双路共享文件'),('distinct','双路独立文件')]:
        v=[z for z in x if (z['n']==1 if k=='single'else z['n']==2 and z['backing']==k)]
        gmean=lambda name:geometric_mean(z[name]for z in v)
        short.append([label,value(gmean('rate')),value(gmean('inclusive')),f"{gmean('speedup'):.3f}×",f"{gmean('efficiency'):.1%}",value(max(s['peak_private_observed']for s in v))])
    live_rows=[]
    for item in sorted(g,key=lambda z:(z['block'],z['n'])):
        y=series[item['tag']]['counts']
        live_rows.append(['普通'if item['case']=='castle'else'魔镜 10',item['n'],value(item['rate']),value(y['aggregate_combat_hz']),f"{item['efficiency']:.1%}",value(item['peak_private_observed'])])
    b.add('concurrency','早期配置的并行和只读共享对照',tb(['自主入口','进程','总输入/秒','战斗观察/秒','扩展效率','私有峰值 MiB'],live_rows)+
        caption('合计输入按第一路开始到最后一路结束的公共墙钟跨度计算，包括热重置。魔镜 10 单路有一段提前死亡。效率以对应单路为参照。私有峰值为同时采样到的私有量之和。')+
        detail('同一树人输入带的 40 个短片段',tb(['设置','总输入/秒','含启停输入/秒','相对单路','效率','私有峰值 MiB'],short)+
               caption('780 对相关比较均得到相同按键、可见核心、固定步数和随机状态。该资格只适用于 6,000 输入的短回放。只读文件共享有磁盘收益，未证明能明显降低物理内存。')))

def reuse_page(b):
    raw=b.get('核验/steady_pair25_health.json');s=b.get('核验/steady_pair25/services.json')[0]
    probe=b.get('核验/boundary25_review.json')['summary'];signal=b.get('核验/steady_pair25_signals.json')
    errors=sum(t['stalled']for t in (x['metrics']for x in raw['cases'].values()))
    segments=[]
    for j,x in enumerate(raw['cases'].values()):
        squares=[]
        for row in x['episodes']:
            category,label=('failure','停')if row['why']=='no progress'else('trigger','话')if row['dialogue']else('healthy','达')
            squares.append(f'<span class="{category}">{label}</span>')
        segments.append('<div class="lane"><strong>进程 '+str(j+1)+'</strong><div class="strips">' +''.join(squares)+'</div></div>')
    figure='<figure class="segments">'+''.join(segments)+'<figcaption>由左到右为各段顺序。达表示达到控制上限，话表示达到上限时 NPC 对话仍在进行，停表示无进展终止。</figcaption></figure>'
    table=[]
    for k,name in [('open','对话中重置'),('settled','正常结束后重置'),('cold','改用新进程')]:
        q=probe[k]
        table.append([name,f"{q['triggered']}/{q['total']}",q['next_room_median'],f"{q['tail_median']:,}",f"{q['active_combat_median']:,}",f"{q['second_start_median']:.2f}"])
    b.add('lifetime','长期复用失败，如何定位到切换时机',
          f'<p class="lead caution">两路均正常退出，但 {errors}/{s["episodes"]} 段无进展。首次持续试验未通过。</p>'+
          sentence(f"共 {s['controlled_inputs']:,} 次输入，活跃 {s['wall_active']/60:.1f} 分钟，两个进程先后在第三章对话打开时达到采样上限。之后每个无进展段都伴随同一文字协程异常。")+
          figure+'<h3>九组独立边界干预</h3>'+tb(['条件','下一段越界','末房间','末尾阻塞输入','有效战斗观察','重启及重置秒'],table)+
          caption('后三项数量与时长取中位数。所有后续片段都返回了 28,800 个控制，只检查进程退出或按键总量会漏报。初次长测有 200 个相邻按键差异由输入库清除历史解释。')+
          detail('长测的速率为什么会误导',blocked_rows(next(iter(signal['groups'].values()))['rows'])))
def blocked_rows(rows):
    view=[]
    for stop,label in [(True,'无进展停止'),(False,'达到上限')]:
        q=[v for v in rows if (v['terminal']=='stop')==stop]
        total=sum(v['actual']for v in q);time=sum(v['wall']for v in q);fight=sum(v['exposure']['fighting']['n']for v in q)
        view.append([label,len(q),f"{total:,}",f"{fight:,}",value(total/time),value(fight/time)])
    return tb(['片段','数量','输入','战斗观察','输入/秒','战斗观察/秒'],view)+caption('这里按各个片段自身的活跃秒数相加计算，与进程组的共同时间跨度分开。')
def rotation_page(b,key):
    x=b.get('核验/'+key+'/rotations.json')
    rows=[];allw=Counter();n_issues=0;ends=Counter()
    for width,info in sorted(x['by_width'].items()):
        z=info['results'];ends.update(info['terminals'])
        rows.append([width,z['clients'],f"{z['inputs']:,}",value(z['inputs_per_active']),value(z['inputs_per_elapsed']),value(z['fighting_per_elapsed']),value(info['peak_total'])])
        allw.update(info['logged_exceptions']);n_issues+=len(info['unqualified'])
    v=x['total']['results']
    raw=sum(1 for z in x['series']for log in z['logs']for w in log['episodes']if w['dialogue'])
    stalled=sum(log['metrics'].get('stalled',0)for z in x['series']for log in z['logs'])
    faults=sum(log['metrics'].get('type_fault',0)for z in x['series']for log in z['logs'])
    total_warning=sum(allw.values())
    txt=sentence(f"共 {v['clients']} 个独立客户端，每段结束都重启。{v['inputs']:,} 个输入，{stalled} 次无进展，{faults} 段对话协程越界。{raw} 段结束时对话仍在进行。已执行的启动、控制与退出累计 {v['elapsed']/60:.1f} 分钟。")
    txt+=tb(['并行','客户端','输入','活动输入/秒','含启停输入/秒','含启停战斗观察/秒','私有峰值 MiB'],rows)
    txt+=caption(f"按每次重新准入的实际宽度分组，包含早期完成的双路。因资源不足中断过，分组不构成连续并行试验。额外警告或不合格的客户端组 {n_issues} 个。原生日志还记录 {total_warning} 条异常，未得到全面保真结论。")
    txt+=detail('逐类日志及其审查范围',tb(['类型或来源','出现次数'],[[k,v]for k,v in allw.most_common()])+
          sentence('异常文本只用于定位，需要结合游戏状态和未优化对照判断。没有把出现一行异常视作客户端崩溃，也没有从样本中删除这些记录。'))
    b.add('rotation','独立进程重新验收',txt)
def clocks(b):
    a=b.get('核验/dt_factor25.json')['summary']
    z=b.get('核验/keylong01_double.json')['by_mode']
    team=b.get('核验/reset-intervals.json')['outcome']
    rows=[]
    for c,l in [('castle','普通'),('mirror','魔镜 10')]:
        for k,name in [('none','两侧重设'),('managed','仅延续游戏'),('policy','仅延续控制器'),('both','两侧延续')]:
            y=team[c+'/'+k]
            rows.append([l,name,f"{y['cold']:,}",'、'.join(f'{v:,}'for v in y['hot']),f"{y['rejections']:,}"])
    t=tb(['入口','实时时钟','首次进入房间 3','两次热重置','交互计时拒绝'],rows)
    pairs=[]
    for id_,m in [('simulated/fixed','全局模拟，固定增量'),('simulated/recorded','全局模拟，实测增量'),('bridge/fixed','原全局计时，固定增量'),('bridge/recorded','原全局计时，实测增量')]:
        x=a[id_]
        pairs.append([m,f"{x['position_first_step_divergences']}/{x['n']}",f"{x['prefix_median']:,.0f}",f"{x['core_mean']:.2%}",f"{x['endpoint']}/{x['n']}"])
    old=z['rebase'];new=z['continuous']
    b.add('clock','保真要区分绝对时间、帧时长与物理步数',
       sentence(f"跨局非缩放时间倒退的组，有 {old['across_negative']}/{old['across']} 个可配对的首次按键被标成双击。延续该时间后为 {new['across_flags']}/{new['across']}。输入库标记与角色真的发出动作仍需区分。")+
       detail('重置入口对应的真实控制序号',t+caption('八个独立进程，每个进程一次首段和两次重置。表中只更改实时时钟域。非缩放时间另测。'))+
       tb(['已知时间带回放','首步位置不符','相同位置前缀','核心差异','相同终点'],pairs)+
       caption('同一已录按键的离线诊断。真实帧时长影响了全局积分时，第一帧就会偏离。隔离全局读取后前缀改善，完整终点未改善。不能在自主玩家中使用未来帧间隔。'))
def credits(b):
    x=b.get('核验/owner_review01.json')['jobs']['owner_hits01']['totals']['groups']
    y=b.get('核验/receivers01.json')['all'];v=b.get('核验/lagged_controls25b.json')
    shots=[b.get('核验/native_probe25_'+k+'-binding.json')['assessment']for k in ['a','b']]
    rows=[[n,q['n'],value(q['gross']),value(q['hp']),value(q['credited'])] for k,n in [('direct','玩家直接攻击'),('other','其他角色攻击')]for q in [x[k]]]
    txt=tb(['来源','区间','进度输出','接收方扣血','玩家直接贡献'],rows)+caption(
       f"另按接收方审计，剔除同一时刻也有玩家攻击的情况后，观察到 {y['nonplayer_only']} 条伤害记录由首领造成，共扣血 {y['decrease_in_isolation']:,.0f}。两种计算有重叠，不能相加。")
    txt+=sentence(f"两个新的空白存档有 {sum(t['sensor_missing']for t in shots):,} 个时刻缺少玩家层回读。独立输入库通道缺失 {sum(t['native_missing']for t in shots)} 次。此前历史记录的 82 个非零请求仍缺乏直接证据。")
    txt+=detail('核对决策和实际输入的时间关系',sentence(f"同一行里，感知发生在本次动作之前。使用下一行和末次终点回执，核对了 {v['alignment']['checked']:,} 个有直接探针的输入。{v['alignment']['misaligned']} 处不符。不能据此从旧档推导未观察到的原生回调。"))
    b.add('evidence','实际输出和动作投递的计量边界',txt)

def training_metrics(b,flow):
    groups=b.get('核验/'+flow+'/totals.json')['arms'];rows=[]
    labels=['旧设置同步','地图等待同步','按需等待同步','按需等待异步']if len(groups)==4 else ['原参照同步','优化同步','优化异步']
    for i,title in enumerate(labels):
        q=groups[str(i)]
        rows.append([title,f"{q['inputs']:,}",f"{q['eligible']:,}",q['updates'],value(q['inputs_per_second']),value(q['samples_per_second'])])
    note=''
    if len(groups)==4:
        x=b.get('核验/'+flow+'/scope.json')
        note=f"有 {len(x['not_qualified'])} 个采样片段需单独审查。"
    b.add('samples','真实采样和临时更新的速率',tb(['配置','实际输入','合格样本','更新批次','输入/秒','样本/秒'],rows)+
          caption('从首次控制到最后一批提取、优化器计算及排空。每个场景的实际战斗量会影响合格样本率。参数只在独立内存中更新，行为模型不变。未测长期收敛、策略回传或正式胜率。'+note))
def boundaries(b):
    steps=b.get('核验/variable_periods01.json')['samples'].values()
    total=sum(x['intervals']for x in steps);diff=sum(x['unit_rate_assumption_errors']for x in steps)
    physical=sum(x['models']['reported_next']['measured']for x in steps)
    errors=sum(x['models']['reported_next']['changed']['total']for x in steps)
    r=b.get('核验/branch_pairs01.json')['non_reference']
    b.add('branches','状态恢复和逐帧验证的上限',
       sentence(f'四条自主轨迹的 {total:,} 个区间实际对应 {physical:,} 次固定更新。假定每输入一次物理步会有 {diff:,} 个区间不符。初始时钟余额和区间末尾固定周期可离线核对至 {errors} 个区间不符。')+
       tb(['方式','起点','放行 / 请求','判断中位秒','重置中位秒','真实后续输入'],[
           ['进程内'if v['process']=='warm'else '新进程','树人'if v['case']=='tree'else'普通战斗',
            f"{v['accepted']} / {v['n']}",f"{v['median_to_release_or_refusal']:.3f}",f"{v['median_reset']:.3f}",f"{v['suffixes']:,}"]for v in r])+
       caption('放行要求逐帧前缀、可见状态、输入、随机和物理都通过。这里是受检前缀重放。未实现任意时刻的完整进程克隆，原生进度读取也不足以恢复局内世界。'))
def supervision(b,cut,token):
    c=b.get('成本/'+cut+'/summary.json')
    v=b.get('核验/closure'+token+'.json');x=b.get('核验/rollup'+token+'.json')
    y=v['totals'];low=c['low'];high=c['high'];ctrl=x['totals'];edge=x['edge_frames']
    t=sentence(f"截至这次累计清点，共 {c['closed']:,} 条尝试记录，{y['admissions']:,} 个已准入客户端，{y['clean_exits']:,} 个确认正常退出。实际启动工作的累计运行时间 {c['submitted_hours']:.2f} 小时，客户端 CPU 时间下界 {c['cpu_hours_lower']:.2f} 小时。")
    t+=tb(['系统采样项','全期最低可用量'],[[n,f"{low[k]/1024:.2f} GiB"]for k,n in [('virtual_available','可提交额度'),('physical_free','物理内存'),('system_disk','系统盘'),('gpu_free','整卡显存')]])
    t+=sentence(f"单进程私有内存峰值 {high['peak_private']:,.1f} MiB。所有确认结束的运行中，原件或存档保护警报 {y['save_or_binary_alerts']} 次，强制退出 {y['forcibly_ended']} 次，含超过两秒监测空档的尝试 {y['gaps_over_two_seconds']} 条。")
    if 'sampled_peak' in v:
        if sum(v['sampled_peak'].values())!=c['closed']or sum(v['observed_processes'].values())!=y['samples']:raise ValueError('sampled counts')
        t+=sentence(f"所有资源采样里同时观察到的游戏进程最高为 {y['largest_observed_cohort']} 个。一个工作组可顺序启动多份新进程。统计全程启动次数与观测并行峰值时分开记账。")
        t+=detail('各组的实际并行峰值',tb(['同时在场的进程数','工作组数'],[
            ['无监测记录'if k=='missing'else k,n]for k,n in v['sampled_peak'].items()]))
    t+=detail('原始按键分母和中断',
       sentence(f"有结果的工作共 {ctrl['framed']:,} 次输入，另外有 {ctrl['partial']:,} 个部分完成输入。专用逐步计量文件覆盖 {ctrl['metered']:,} 行。{ctrl['unobserved']:,} 个完成输入没有标准计量文件，部分可另用决策或原生记录核查。")+
       sentence(f"按相邻位推算有 {edge.get('adjacent',0):,} 个异常时刻，其中 {edge.get('with_native_clear',0):,} 个有原生清理和历史状态支持，{edge.get('unresolved_edge',0):,} 个仍未获直接解释。")+
       sentence('未完成或拒绝的尝试包括 '+'、'.join(c['failed'])+'。')+
       caption('累计切面不能跨版本相加。包括历史、负结果与中断，没有对电费、用户已有硬件成本或所有研发时间定价。监督采样可能漏掉瞬时峰值。'))
    b.add('cost','整体成本、系统保护和异常',t)
def guide(b,live_key,demand_key):
    fixed=b.get('核验/fresh_main01/summary.json')
    auto=b.get('核验/'+live_key+'.json')['all_blocks']['map_stock']
    service=b.get('核验/'+demand_key+'.json')['all_blocks']['paired']['combat_rate']['ratio']
    controls=auto['speed']['result'];combat=auto['fighting']['result']
    rows=[]
    for name,base,quantity,effect0 in [('相同按键重放','带相同仪表的原设置','输入率',fixed['ratios']['active']),
            ('自主出发，仅等地图','原控制器二进制','输入率',controls),
            ('自主出发，仅等地图','原控制器二进制','战斗观察率',combat),
            ('另等未就绪资源','同一程序只记录资源','战斗观察率',service)]:
        rows.append([name,base,quantity,pct(effect0['estimate']-1)if effect0 else'证据不足',ci(effect0)])
    txt=reference('速度要看具体工作。固定按键适合测引擎成本，自主操作还会改变玩家所处的场景。')+tb(
       ['测试条件','比较基准','计量口径','配对变化','95% 区间'],rows)
    txt+=caption('每个起点分别合并重复，再跨起点得到配对几何均值。起点是重抽样单位，不能相加这些比例。战斗观察率只统计有战斗目标且能够行动的控制时刻。')
    txt+=sentence('本机工程研究优先使用一个 Unity 工作线程、受检对象查询和独立进程。城堡交互加入按需资源等待。两路只在资源充足且工作量已受检时使用。完整轨迹、任意存档与胜率仍未获验证。')
    b.add('guide','怎样读这几种速度',txt)

def time_distribution(b,profile,stalls):
    raw=b.get('核验/'+profile+'.json')['by_width']
    minutes=b.get('核验/'+stalls+'.json')['panels']['all']
    legend=[('engine_window','动作发出至回调'),('observe','状态采集'),('decide','规划推理'),('outside_window','控制窗口外'),('small','记录与其余控制器')]
    body=sentence('按每个进程的活跃时间分摊。两路时各自的活跃时间可能重叠。首项还包括原生等待和游戏脚本。')
    rows=[]
    for width,title in [('1','单路'),('2','双路')]:
        f=raw[width]['breakdown'];values=[f[k]['fraction']if k!='small'else f['record']['fraction']+f['agent_other']['fraction']for k,_ in legend]
        if abs(sum(values)-1)>1e-6:raise ValueError('profile accounting')
        rows.append([title,*[f'{v:.2%}'for v in values]])
        bars=''.join(f'<span style="width:{100*v:.6f}%" class="weight w{i}"></span>'for i,v in enumerate(values))
        body+=f'<div class="worktime" aria-hidden="true"><span>{title}</span><div>{bars}</div></div>'
    body+='<div class="workkey" aria-hidden="true">'+''.join(f'<span><i class="w{i}"></i>{label}</span>'for i,(_,label)in enumerate(legend))+'</div>'
    body+=tb(['工作量',*[l for _,l in legend]],rows)
    top=raw['1']['groups']['slowest_one_percent'];s=minutes['bins']['500']
    body+=sentence(f"逐段最慢的约 1% 间隔，占单路总活跃时间的 {top['us']/raw['1']['client_us']:.1%}。在所有长段中，策略主体有 {s['n']} 次超过半秒。其中 {s['no_network']} 次未记录五类网络调用，{s['with_gc']} 次伴随回收计数增长。重合不等于因果。")
    t=[]
    for key in ('10','50','100','250','500','1000'):
        g=minutes['bins'][key]
        t.append([key,g['n'],f"{g['time_s']:.2f}",g['no_network'],g['with_gc'],g['combat']])
    body+=detail('按不同停顿阈值查看',tb(['超过毫秒','次数','合计秒','未调用网络','回收计数增加','战斗中'],t)+caption('相邻行存在包含关系，不能求和。回收计数在下一控制读取。'))
    b.add('burden','长段的平均耗时和少数长停顿',body)

def press_evidence(b,label,independent):
    r=b.get('核验/'+label+'.json');a=r['totals'];x=r['conflicts']
    q=b.get('核验/'+independent+'.json')
    if q['counts']['pairs']!=a['paired']or q['counts']['flag_mismatch']!=a['native_flag_error']:raise ValueError('different press count')
    rows=[]
    for j,v in enumerate(r['observations'].values()):
        z=v['total'];d=v['conflicts']
        rows.append([('人工节奏'if v['role']=='regular'else'自主控制')+str(1+j//2),z['paired'],z['at30'],z['double30'],d['step_first_flag'],d['round_end_flag']])
    body=sentence(f"从输入库直接读取 {a['presses']:,} 次按下，{a['paired']:,} 对有前次按下。按实测时间差和半秒阈值复算，{a['native_flag_error']} 次分类不符。")
    body+=tb(['来源','可配对','间隔 30 帧','其中标双击','先除后加不符','末端舍入不符'],rows)
    body+=caption(f"原先的单精度除法再相加，有 {x['step_first_timestamp']:,} 次读数不同。只在最后舍入时有 {x['round_end_timestamp']:,} 次不同。能区分两种分类的 {a['discriminating']} 对全部来自人工输入。")
    body+=sentence('原来的两次警报没有直接读数，保持原验收结论。记录到双击标志也不等于角色已经发出了二次动作。')
    b.add('precision','两次按键相隔半秒，输入库怎样判断',body)

def incident_context(b,label):
    g=b.get('核验/'+label+'.json')['overview'];rows=[]
    for key,title in [('stock_0','旧程序默认队列'),('stock_1','旧程序单工作线程'),('candidate','独立进程候选')]:
        if key not in g:continue
        a=g[key]
        rows.append([title,a['clients'],a['visible_ch3'],a['containing'],a['chest'],a['with_later_stage']])
    b.add('incidents','宝箱异常出现在什么阶段',tb(['独立进程','总数','见到第三章','有异常的进程','出现次数','之后又加载场景'],rows)+
          caption('只统计原生日志中能定位到宝箱丢弃的异常。后续加载记录表示客户端仍有推进，缺少下一条记录不能直接推断崩溃。观察时长、经历的场景和条件不同，不比较异常率。'))

def write(args):
    root=args.evidence.resolve();b=Book(root)
    import stage_findings as facts
    if args.finalists:facts.confirmation(b,args.finalists)
    if args.cold_width:facts.cold_width(b,args.cold_width,args.more_keys)
    if args.fixed_queue:facts.fixed_queue(b,*args.fixed_queue)
    if args.wave:facts.rotation_test(b,*args.wave)
    if args.schedule_review:facts.timing_recovery(b,args.schedule_review)
    if args.room_check:facts.additional_width(b,args.room_check,args.larger or [])
    if args.late:facts.late_game(b,args.late)
    if args.ending:facts.ending_events(b,args.ending)
    if args.mirror:facts.mirror_events(b,args.mirror,args.more_mirror)
    if args.live and args.demand:guide(b,args.live,args.demand)
    open_study(b)
    if args.live:live(b,args.live,args.demand)
    if args.common:facts.common_exposure(b,args.common)
    scaling_page(b);reuse_page(b)
    if args.rotations:rotation_page(b,args.rotations)
    if args.incidents:incident_context(b,args.incidents)
    if args.exposure:facts.exposure(b,args.exposure)
    if args.closing:facts.log_boundaries(b,*args.closing)
    demand_mechanism(b);clocks(b)
    if args.donor:facts.independent_time(b,args.donor)
    if args.loops:facts.loop_costs(b,*args.loops,mesh=args.mesh)
    if args.press:press_evidence(b,*args.press)
    cost_layers(b)
    if args.cost_detail:time_distribution(b,*args.cost_detail)
    if args.routes:facts.query(b,args.routes)
    if args.transactions:facts.cost_paths(b,args.transactions)
    training_metrics(b,args.flow)
    if args.stream:facts.final_samples(b,args.stream)
    if args.networks:facts.network_time(b,args.networks)
    credits(b);boundaries(b)
    if args.action:
        facts.decisions(b,args.action)
        if args.curve:facts.response(b,args.curve,args.action)
        if args.shifts:facts.shifted_presses(b,args.shifts,args.action)
    if args.ready:facts.availability(b,args.ready)
    if args.held_clocks:facts.held_clocks(b,*args.held_clocks)
    if args.direction:facts.directional(b,*args.direction,gate=args.gate)
    if args.increment:facts.delta_cost(b,args.increment)
    if args.burst:facts.incident(b,args.burst)
    if args.recovery:facts.recovery(b,args.recovery)
    if args.host_followup:facts.host_followup(b,args.host_followup)
    if args.intake:facts.intake_checks(b,*args.intake,live=args.extra_margin,interruption=args.intake_stop)
    if args.provisional:facts.interrupted_inventory(b,args.cost,args.provisional)
    else:supervision(b,args.cost,args.token)
    doc=b.render_stage(args.stamp)
    output=args.output
    if output.suffix!='.html'or output.exists()or output.absolute()!=output.resolve():raise ValueError('new output file only')
    if len(doc.encode('utf8'))>900000 or '<script'in doc:raise ValueError('static offline research file required')
    metadata=output.with_suffix('.sources.json')
    if metadata.exists():raise ValueError('source manifest exists')
    with output.open('x',encoding='utf8',newline='\n')as f:f.write(doc)
    manifest=dict(report=sha(output),data=b.refs,sections=b.count,code={f:sha(HERE/f)for f in ['research_report.py','stage_report.py','stage_findings.py','report.css','stage.css']})
    with metadata.open('x',encoding='utf8',newline='\n')as f:json.dump(manifest,f,ensure_ascii=False,sort_keys=True,indent=2)
    print('PASS static book',b.count,len(b.refs),output.stat().st_size)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('evidence',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--cost',default='snapshot07');p.add_argument('--token',default='07')
    p.add_argument('--live');p.add_argument('--demand');p.add_argument('--rotations')
    p.add_argument('--flow',default='trainflow01')
    p.add_argument('--cost-detail',nargs=2,metavar=('PROFILE','STALLS'))
    p.add_argument('--press',nargs=2,metavar=('RECORDED','INDEPENDENT'))
    p.add_argument('--incidents')
    p.add_argument('--more-mirror')
    p.add_argument('--provisional')
    p.add_argument('--intake',nargs=2);p.add_argument('--extra-margin');p.add_argument('--intake-stop')
    p.add_argument('--burst')
    p.add_argument('--cold-width',nargs='+');p.add_argument('--recovery');p.add_argument('--held-clocks',nargs=2)
    p.add_argument('--schedule-review')
    p.add_argument('--fixed-queue',nargs=3);p.add_argument('--host-followup')
    p.add_argument('--wave',nargs=2);p.add_argument('--room-check');p.add_argument('--larger',nargs='+')
    p.add_argument('--closing',nargs=2);p.add_argument('--direction',nargs=3);p.add_argument('--gate');p.add_argument('--more-keys')
    p.add_argument('--loops',nargs=2,metavar=('MAIN','CANVAS'))
    for field in ('finalists','common','routes','transactions','action','stream','networks','increment','donor','exposure','mesh','late','ending','mirror','curve','shifts','ready'):p.add_argument('--'+field)
    p.add_argument('--stamp',default='Windows 11 · 独立环境实测')
    write(p.parse_args())
