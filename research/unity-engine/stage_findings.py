"""Optional measured additions to the standalone research report. No game or network I/O."""
from research_report import esc,tb,detail,pct
from statistics import median

def line(s,cls=''):
    return '<p'+(f' class="{cls}"'if cls else'')+'>'+esc(s)+'</p>'
def number(v):return '未测'if v is None else f'{v:,.1f}'
def span(v):
    if not v or not v.get('interval'):return '无完整区间'
    return ' 至 '.join(pct(a-1.)for a in v['interval'])
def effect(v):return pct(v['estimate']-1)if v else'无法计算'
def confirmation(b,key):
    v=b.get('核验/'+key+'.json')
    labels={'stock':'封存旧程序','reference':'同仪表参考','candidate':'选定配置'}
    arm=v['by_arm'];rows=[];metrics=[]
    for k,title in labels.items():
        if k not in arm:continue
        q=arm[k];z=q['median']
        rows.append([title,f"{q['inputs']:,}",number(q['rate']),number(q['combat']),number(q['combat_inclusive']),
            f"{q['room10']}/{q['episodes']}",q['terminal'].get('death',0)])
        metrics.append([title,number(q['average_cpu']),number(q['max_private']),f"{z['start']:.2f}",f"{z['reset']:.2f}",
                number(z.get('max_core')),number(z.get('p99',0)/1000)if 'p99'in z else '未测'])
    contrasts=[]
    for group,y in v['all_blocks'].items():
        a,c=group.split('_');x=y['metrics']
        for k,tag in [('rate','输入'),('inclusive','含启停输入'),('combat','战斗观察'),('combat_inclusive','含启停战斗观察')]:
            r=x[k]
            contrasts.append([labels[a]+' 比 '+labels[c],tag,effect(r['registered']),span(r['registered']),number(r['absolute']['mean'])])
    name='candidate'if 'candidate'in arm else'reference'
    main=v['all_blocks'][name+'_stock']['metrics'];a=main['rate']['registered'];d=main['combat']['registered']
    top=line(f"六个新的城堡起点，{labels[name]}相对旧程序每秒实际控制变化 {effect(a)}，可用战斗观察变化 {effect(d)}。",'lead')
    top+=tb(['条件','总输入','输入/秒','战斗观察/秒','含启停战斗观察/秒','房间 10','提前死亡'],rows)
    top+=line(f"独立起点包括普通零与满天赋、魔镜 0、4、7、10，魔镜保留对应科技。两次重复按相反顺序运行。完成且无所列警报的起点为 {len(v['accepted'])}/6。表中速度以总量除以总时长，首行文字按起点配对。",'caption')
    choice=v['choice'];cost={'original':'沿用旧估值和文件追加','both':'报价内复用相同的文本判定，单段保持写入文件打开'}[choice['transactions']]
    index='独立对象池和场景树查询'if choice['index']else'只用受检的场景树查询'
    top+=line(f"本次配置使用{index}，{cost}。两种工程配置都按需等待，保留原生回调。所有试验使用独立进程和冻结的玩家策略。")
    top+=detail('按起点配对的速率对照',tb(['版本','单位时间工作','相对变化','95% 区间','每秒绝对差'],contrasts)+
        line('配对变化按六个起点几何平均，绝对差是起点内重复值的算术均值差。自主运行的场景和动作可能变化。试验未估计胜率。','caption'))
    top+=detail('启动、重置、资源和延迟',tb(['条件','CPU 秒/万输入','峰值 MiB','启动秒','重置秒','最慢策略毫秒','间隔 P99 毫秒'],metrics)+
        line('CPU 值按输入量加权，峰值为各独立进程的最大记录，时间项为单独进程数值的中位数。旧二进制的内部计时缺失。','caption'))
    b.add('independent','新起点上的直接复验',top)

def common_exposure(b,key):
    v=b.get('核验/'+key+'.json')['analyses']['map_stock'];e=v['contrasts']
    labels=[('observed','观察到的全部输入'),('local','同起点的共同长度'),('shared','前 4,800 个输入')]
    rows=[]
    for k,title in labels:
        a=e[k]
        rows.append([title,f"{a['reference']['eligible']:,}",f"{a['candidate']['eligible']:,}",number(a['reference']['combat']),number(a['candidate']['combat']),effect(a['hz']['ratio'])])
    x=v['first_summary']
    lo,hi=x['mean_bounds']
    b.add('common','提前死亡能解释多出的战斗观察吗',
       tb(['范围','旧战斗观察','新战斗观察','旧每秒','新每秒','输入速率变化'],rows)+
       line('只等待地图的早期研究版本和封存旧程序。同样数量的输入可能对应不同场景。前 4,800 次控制中旧程序在全部起点都还没有可用战斗观察，不用零作分母。','caption')+
       line(f"每次都达到了 1,000 次可用战斗观察。{x['faster']}/{x['valid']} 个起点上，新版本的时间上界早于原版本下界。六个起点平均提前 {-hi:.2f} 至 {-lo:.2f} 秒，这是批次的时间界限。"))

def query(b,key):
    x=b.get('核验/'+key+'.json');a=b.get('核验/split_check25.json')['totals']['native_checks']
    z=x['all_cases'];r=z['ratios']
    rows=[[title,effect(r[k]),span(r[k]),f"{r[k]['gt1']}/{r[k]['n']}"]for k,title in
         [('common_rate','共同前缀速度'),('active','全部活跃速度'),('inclusive','含启停速度'),('cpu','每万输入 CPU'),('private','私有内存'),('refresh','对象刷新耗时'),('p99','P99 间隔')]]
    txt=line(f"先用 Unity 原查找直接核对 {a['typed_sampled']+a['pool_sampled']:,} 次，未见数量、身份或次序错误。再在 24 个既有工程起点上各用两种配置重复两次，测试把有生命周期观察的调用交给对象池索引。")
    txt+=tb(['指标','配对变化','95% 区间','数值增加的起点'],rows)
    costs=['observable_drift','physics','terminal_disagreement'];names=['核心分歧','物理分歧','终止原因分歧'];d=[]
    for k,title in zip(costs,names):
        q=z['drift'][k]['ab_minus_within']
        d.append([title,f"{q['mean']*100:+.2f}",' 至 '.join(f'{v*100:+.2f}'for v in q['interval'])])
    txt+=detail('额外分歧及异常',tb(['跨组减组内均值','百分点','95% 区间'],d)+
       line(f"96 次运行中有 {sum(bool(r['issues'])for r in x['rows'])} 次被标记。未逐次核对的调用不能按成功核对计数。不能从没有显著差异推出等价。",'caption'))
    b.add('query','两条查询路径组合还有多少收益',txt)

def cost_paths(b,key):
    x=b.get('核验/'+key+'.json');t=b.get('核验/pred_double25.json');p=t['by_mode']
    q=b.get('核验/journal_check25.json')['by_arm']['check']
    text=line(f"三个进程内 12 个报价分别用两种方法交错计算。分数与解释相同，等量估值时间从 {p['native']['seconds']:.3f} 秒变为 {p['memo']['seconds']:.3f} 秒。")
    text+=line(f"另将相同的 {q['lines']} 条交易记录写到两个文件。镜像总是后写，保持文件打开且逐条刷新。{q['bytes']:,} 字节一致。原追加调用累计 {q['writing']['nativeTicks']:.3f} 秒，镜像累计 {q['writing']['candidateTicks']*1000:.1f} 毫秒。")
    labels=[('original','基线'),('text','只复用判定'),('file','只复用文件句柄'),('both','同时启用')];rows=[]
    for k,title in labels:
        s=x['by_arm'][k]
        rows.append([title,number(s['rate']),number(s['combat']),number(s['max_core_median_ms']),s['inputs_above_100ms'],number(s['cpu_10k']),number(s['peak_private'])])
    text+=tb(['自主条件','输入/秒','战斗观察/秒','最慢决策毫秒','超过 100 毫秒','CPU 秒/万输入','私有峰值 MiB'],rows)
    text+=line('四轮平衡顺序，每种条件各四次。每一轮都从同一普通城堡起点出发。最慢决策取每个进程最大值的中位数。局部估值的加速不能等同于游戏加速。','caption')
    meters=[]
    for code,meaning in [('rate','活跃输入率'),('combat','可用战斗观察率'),('max_core','最长决策耗时')]:
        w=x['contrast'][code]['ratios']
        if w:meters.append([meaning,*[effect(w[k])for k in ['text','file','interaction','both_vs_old']],span(w['both_vs_old'])])
    if meters:text+=detail('单独影响与组合表现',tb(['指标','判定主效应','写入主效应','交互比变化','联合比基线','联合 95% 区间'],meters)+
       line('主效应在另一开关两个取值上按乘法合并。区间反映相同起点的四次顺序轮换，不能外推至其他难度。','caption'))
    b.add('price','局部提速是否带来实际收益',text)

def decisions(b,key):
    raw=b.get('核验/'+key+'.json');p=raw['description'];q=p['totals']
    t=line(f"重新录制 {q['assigned']} 个未使用过的工程入口，其中 {q['observed_action']} 个出现符合条件的首次防御冲刺。{q['replayed']} 组进入重放，{q['same_pre_action']} 组在动作前满足可见状态、按键、建议、随机状态与物理的一致性检查。")
    rows=[]
    for k in ('12','24','60','180'):
        x=p['windows'][k]
        rows.append([k,x['complete'],x['accepted'],x['better_taken'],x['more_taken'],x['higher_progress'],x['lower_progress']])
    t+=tb(['控制时刻','记录够长','允许比较','少受伤','多受伤','进度输出增','进度输出减'],rows)
    t+=line('均指保留防御冲刺相对于只去掉该次冲刺。之后的按键仍来自原始文件。只解释可比的动作后果，不能归因为神经网络，也不能当作更换整局策略的收益。','caption')
    cases=[]
    for k,x in raw['cases'].items():
        m=raw['metadata'][k];a=x['context']['selected']['index']
        rate=x['windows']['60']if x.get('checked')else None
        r=rate['results']if rate else None
        label='无合格动作'if a is None else '来源未过检'if not x.get('checked')else '保护或回读警报'if x['flags']else '动作前不同'if not x['prefix']else '未确认按键'if not x['observed']else '观察不足'if not rate['complete']else '重复不一致'if not rate['repeatable']else '允许比较'
        title=('第'+str(m['chapter'])+'章首领'if m['scene']=='boss'else'普通房')
        cases.append([title,'普通模式'if m['difficulty']<0 else '魔镜 10','零'if m['traits']=='none'else'满',a if a is not None else '—',label,
              number(r['avoided'])if r else'—',number(r['gross'])if r else'—'])
    t+=detail('主要窗口的全部尝试',tb(['入口','难度','天赋','按下序号','60 帧条件','少受伤','进度伤害差'],cases)+
         line('进度累计伤害包含非玩家来源。末端没有对应状态时不补齐，不用短窗口代替主要窗口。','caption'))
    b.add('intervention','保留一次冲刺，后续会怎样',t)

def network_time(b,key):
    data=b.get('核验/'+key+'.json')['groups']
    kinds=[('Risk','风险'),('Forecast','短期预测'),('Guard','防御'),('Impact','接触时间'),('Transit','地形移动')]
    scope=[(name,label)for name,label in [('stock','旧程序'),('reference','同仪表参考'),('candidate','新配置')]if name in data]
    rows=[]
    for key,label in kinds:
        values=[]
        for tag,_ in scope:
            v=data[tag]['scope'][key];values.append(number(v['us_per_call']))
        item=data[scope[-1][0]]['scope'][key]
        bins=item['active_input_us']or{}
        rows.append([label,*values,f"{item['calls']:,}",number(bins.get('p95')),number(bins.get('p99'))])
    t=tb(['调用类别',*[label+'均值'for _,label in scope],'末组调用数','末组 P95','末组 P99'],rows)
    t+=line('时间单位为微秒。均值为每次调用的累计计时除以调用次数。P95 与 P99 是该类网络发生过调用的控制时刻内的合计时间，一个时刻可以调用多次。','caption')
    t+=detail('所有调用相对自主时长的比重',tb(['条件','实际输入','网络调用','时长占比','计数核对警报'],[
         [name,f"{data[k]['frames']:,}",f"{data[k]['entries']:,}",f"{data[k]['raw_time_share']:.2%}",len(data[k]['precision_flags'])]for k,name in scope])+
          line('网络观测窗口包括原程序计量边界内的记账与部分转换。各组遭遇与调用组合不同。不能把差异当作关停网络或迁移到显卡后的收益。'))
    b.add('networks','五类网络在真实决策里用了多久',t)

def delta_cost(b,key):
    v=b.get('核验/'+key+'.json');a=v['totals'];m=v['measured'];limit=v['standard_limits']
    t=line(f"本次恢复后执行 {v['attempts']} 个新登记任务，准入 {a['admissions']} 个客户端，确认退出 {a['closed']} 个。记录到 {a['frames']:,} 个完成输入。重复启动、多个客户端和完整游戏的数量各不相同。")
    t+=tb(['标准预算','启动前读数','可准入','提交约束','物理约束'],[
        [k+' 路',info['total'],info['reasons'].get('eligible',0),info['reasons'].get('commit',0),info['reasons'].get('physical',0)]
        for k,info in sorted(limit.items(),key=lambda kv:int(kv[0]))])
    t+=line('资源不足原因可以重叠。这里只统计标准每实例预算的预检，选好固定案例的短回放另有专用预算。实际准入还受后续预约、负载和安全检查影响。','caption')
    t+=line(f"本次累计有 {len(v['quarantines'])} 条任务记录出现预留或压力警告。最低系统盘余量 {m['system_disk']['min']/1024:.2f} GiB，最低可提交 {m['virtual_available']['min']/1024:.2f} GiB，最低物理可用 {m['physical_free']['min']/1024:.2f} GiB。")
    t+=detail('任务与进程的计数口径',tb(['每份记录接入进程总数','任务数'],[[k,n]for k,n in sorted(v['admitted_width'].items())])+
       line(f"本批启动器累计 {a['elapsed']/3600:.2f} 小时，已记录客户端 CPU 下界 {a['cpu_low']/3600:.2f} 小时。只对比两次已封存的任务清单，包含拒绝和各类工程工作。接入进程总数包括无重叠的冷启动，例如两路各启动三次合计六个进程。"))
    b.add('delta','本次资源边界与准入次数',t)

def final_samples(b,key):
    z=b.get('核验/'+key+'/totals.json')['arms'];x=b.get('核验/'+key+'/scope.json')
    g=b.get('核验/'+key+'_proof.json')
    rows=[]
    for i,title in enumerate(['旧设置同步','当前环境原路径','新配置同步','新配置流水线']):
        v=z[str(i)];m=g['totals'][str(i)]
        rows.append([title,f"{v['inputs']:,}",f"{v['eligible']:,}",v['updates'],number(v['samples_per_second']),
                     number(m['inclusive_samples_s']),number(1000*v['drain'])])
    t=tb(['普通模式同起点','控制','样本','批次','采样更新/秒','含启停样本/秒','总排空毫秒'],rows)
    t+=line(f"每组两个新进程，单段上限 38,400 次控制。用冻结的真实玩家产生样本，仅更新独立内存副本并离线重算结果。首列速率按合格样本计。另有 {len(x['not_qualified'])} 段需复查。未测长期学习或策略反馈。",'caption')
    b.add('stream','新配置上的样本提取和临时更新',t)
def loop_costs(b,clock,canvas,mesh=None):
    x=b.get('核验/'+clock+'.json')
    view=b.get('核验/'+canvas+'.json')
    groups=x['by_mode'];f=groups['auto'];replay=groups['tape']
    labels=[('Update/ScriptRunBehaviourUpdate','脚本更新'),
      ('Update/ScriptRunDelayedDynamicFrameRate','延后脚本更新'),
      ('PostLateUpdate/PlayerUpdateCanvases','画布'),
      ('FixedUpdate/Physics2DFixedUpdate','二维物理'),
      ('PreLateUpdate/ScriptRunBehaviourLateUpdate','较晚脚本更新'),
      ('PreLateUpdate/DirectorUpdateAnimationBegin','动画开始')]
    rows=[[name,number(dict(replay['main_phases']).get(k)),number(dict(f['main_phases']).get(k))]for k,name in labels]
    text=tb(['主循环区间','固定按键重放，微秒/输入','自主片段，微秒/输入'],rows)
    text+=line(f"116 个阶段分别标记，固定按键重放的共同前缀速率相对未加阶段标记变化 {effect(x['ratio'])}。两个带标记的自主片段共 {f['inputs']:,} 个控制。控制器和原生任务会在这些区间内运行，不能把这些时间和算法计时直接加在一起。",'caption')
    z=view['stats']['auto'];weights=sorted(z['methods'].items(),key=lambda x:-x[1]['own_s'])
    details=[[name,v['calls'],number(v['own_s']*1e6/z['inputs']),f"{v['own_s']/z['window_s']:.2%}"]for name,v in weights if v['calls']]
    text+=detail('进一步测量画布管理方法',tb(['进入调用','次数','扣除已测子调用后微秒/输入','占画布区间'],details)+
        line(f"另测两个带画布观察的自主进程。画布区间 {z['window_s']:.2f} 秒，已测方法内部合计 {z['measured_s']:.2f} 秒。未归入这些方法的 {z['other_s']:.2f} 秒可能包含原生工作、未观察到的逻辑和等待。额外观察器标记的异常组有 {len(view['issues'])} 个。"))
    if mesh:
        v=b.get('核验/'+mesh+'.json')['autonomous_long']
        eff=v['optimistic_speed_clamped']-1
        text+=line(f"另有 {v['calls']:,} 次图像填充，其中 {v['counts']['position']:,} 次在数量相同后仍看到位置不同。即使把未判定和有限匹配的部分都按零耗时处理，复用上一次输出的理论直接增幅也只有 {eff:.2%}。")
        text+=line(f"检查本身累计用去 {v['probe']:.3f} 秒。没有启用几何结果替代，没有跳过任何画布回调。这个估计只针对当前方法在两个长片段内的时间。",'caption')
    b.add('loopdetail','原引擎和画布时间分解',text)
def independent_time(b,key):
    z=b.get('核验/'+key+'.json')['summary']
    rows=[]
    for k,title in [('fixed','固定时长'),('normal','另一条普通轨迹'),('mirror','另一条魔镜轨迹')]:
        t=z[k]
        rows.append([title,f"{t['measured']:,}",number(t['mean_position']),f"{t['core']:.2%}",f"{t['room_agreement']}/8",f"{t['end_agreement']}/8",t['flagged']])
    t=tb(['时间来源','输入','位置前缀','核心分歧','第三房间到达相符','终点相符','来源或运行警报'],rows)
    t+=line('只改变已指定的时间读取点，不使用目标自身的未来时间间隔。使用另外一条魔镜时间序列也能延长部分位置前缀，终点一致数未增加。四个起点的历史固定按键分析不能说明自主操作应当使用哪一条时间带。','caption')
    b.add('cadence','从无关的时钟记录能得到什么',t)
def exposure(b,key):
    x=b.get('核验/'+key+'.json')
    rows=[]
    for group,items in x['cohorts'].items():
        for q in items:
            w=q['exposure'];s=bool(w and w['observed'])
            name='旧程序'if q['original']else'工程参考'if q['role']=='reference'else'选定配置'
            rows.append([name,'默认'if not q['threads']else q['threads'],f"{q['maximum']:,}",f"{q['size']:,}",q['chamber'],
               '见到'if s else '未见'if w else '缺数据',len(q['hooks'])])
    earlier=x['screen'];long=x['cohorts']['extended']
    t=line(f"早期旧程序有 {earlier['logs']} 份日志，其中 {earlier['available']} 份有稀疏状态文件，只有 {earlier['present']} 份观察到已装备食尸鬼。追加 {len(long)} 次更长的旧程序运行后，{sum(bool(r['hooks'])for r in long)} 份也出现同类组件异常。")
    t+=tb(['实际程序','作业线程','控制预算','实际输入','末房间','观察到食尸鬼','相关异常'],rows)
    t+=line('延长旧程序观察时间会改变接触机会，只用于判断是否出现同类记录。不能从日志缺失推断未出错，也不比较错误发生率。','caption')
    b.add('exposure','组件异常先核对接触机会',t)
def late_game(b,key):
    q=b.get('核验/'+key+'.json')['groups'];rows=[];stages=[]
    def limits(x):
        if not x:return '部分未到达'
        return '–'.join(f'{v:.1f}'for v in x['active'])
    for k,tag in [('old_default','旧版默认队列'),('old_one','旧版单工作线程'),('candidate','选定配置')]:
        z=q[k];t=z['stages']
        rows.append([tag,z['n'],f"{z['controls']:,}",number(z['rate']),number(z['combat']),number(z['cpu10k']),number(z['peak']),z['chest']])
        stages.append([tag,*[f"{t[g]['reached']}/{z['n']}"for g in ('3','4','5')],limits(t['3']['median_if_all']),limits(t['4']['median_if_all'])])
    body=line('普通满天赋，起点及控制上限相同。候选是看到首条旧程序的长段后追加的，每个进程最多 288,000 次真实控制。')+tb(
       ['程序','到第 3 章','到第 4 章','到第 5 章','第 3 章活跃秒','第 4 章活跃秒'],stages)
    body+=line('时间只在该条件的全部重复均到达时给出。上下界取各进程相应批次时间的中位数。各组没有同期随机交错，不能从这里估计所有玩家的通关时间。','caption')
    body+=detail('实测成本及宝箱相关异常',tb(['程序','进程','实际控制','输入/秒','战斗观察/秒','每万输入 CPU 秒','私有峰值 MiB','宝箱异常'],rows)+
            line('早期结束按实际执行量保留。可用战斗观察不包含对话和不可行动的时刻，未计为奖励。','caption'))
    b.add('later','更长观察中推进到哪一章',body)
def ending_events(b,key):
    x=b.get('核验/'+key+'.json')
    rows=[]
    def seconds(s):
        m,r=divmod(round(s),60)
        return f"{m} 分 {r:02d} 秒"
    for i,r in enumerate(x['trials']):
        end=r['last'];name='原生结算与标志相符'if r['confirmed']else'需要进一步检查'if r['ending']=='needs review'else'自然死亡'if r['terminal']=='death'else'至上限未见结算'if r['terminal']=='budget'else'未确认'
        rows.append([i+1,name,end['room'],f"{r['frames']:,}",seconds(r['game_timer']),seconds(r['elapsed_active']),seconds(r['elapsed_inclusive']),sum(r['exceptions'].values())])
    t=tb(['运行','实际结束','末房间','输入','游戏内计时','活跃时间','含启停时间','原生异常'],rows)
    examples=[r for r in x['trials']if r['confirmed']]
    if examples:
        a=examples[0]
        duration=median(r['elapsed_inclusive']for r in examples)
        game=median(r['game_timer']for r in examples)
        t=line(f"同一入口共 {len(x['trials'])} 次运行，其中 {len(examples)} 次有相符结算。结算记录用时的中位数为游戏内 {seconds(game)}，含启停 {seconds(duration)}。",'lead')+t
        t+=line(f"首条核对相符的记录从城堡开始，普通通关标志由未完成变为已完成，终点来源为游戏结算界面。{a['frames']:,} 次控制有 {a['callbacks']:,} 次帧末回调和 {a['fixed']:,} 次固定更新。")
    t+=line('这些是同一普通满天赋工程起点的长段性能记录。实际标志与结算界面同属一个引擎。三种时间使用不同分母。没有恢复个人进度、评估稳定胜率或验证其他难度。','caption')
    b.add('events','长段中的游戏结算证据',t)
def mirror_events(b,key,comparison=None):
    v=b.get('核验/'+key+'.json');rows=[]
    for j,x in enumerate(v['observations']):
        start=x['state']['start'];end=x['state']['end'];r=x['read'];m=x['verification']
        status='证据异常'if not x['evidence_ok']or x['native_alert']else'结算已核对'if m['ending_observed']else'自然死亡'if r['terminal']=='death'else'到达上限'if r['terminal']=='budget'else'未确认'
        chapter=end['chapter'].replace('HardmodeChapter','第 ')+' 章'if 'HardmodeChapter'in end['chapter']else end['chapter']
        rows.append([j+1,'满'if x['role']=='full'else'零',len(start['tech']),f"{r['frames']:,}",chapter,end['room'],number(r['wall']),status])
    t=tb(['进程','魔女天赋','魔镜科技','实际控制','最后章节','房间','活跃秒','状态'],rows)
    t+=line('魔镜 10 的两个新起点各自用两个独立构建。保留全部可用科技。天赋与种子没有完全交叉，不估计天赋效应或稳定胜率。只有结算回调、等级和完成次数均有对应证据时才记为结算。','caption')
    if comparison:
        c=b.get('核验/'+comparison+'.json')['rows']
        full=[r for g in c.values()for z in g.values()for r in z]
        losses=sum(r['terminal']=='death'and r['end']['chapter']=='HardmodeChapter1'for r in full)
        table=[]
        for trait,l in [('full','满'),('none','零')]:
            for role,short in [('stock','旧程序'),('reference','同仪表参考'),('candidate','候选')]:
                items=c[trait][role]
                def pair(fn):return '、'.join(str(fn(v))for v in items)
                def early(v):return v['window']['observed']['1000']
                table.append([l,short,pair(lambda v:v['end']['room']),pair(lambda v:early(v)['first']if early(v)else'未达'),
                    pair(lambda v:round(early(v)['taken'])if early(v)else'未达'),pair(lambda v:early(v)['defensive_edges']if early(v)else'未达')])
        t+=line(f"追加旧程序与未启用交易优化的参考后，共 {len(full)} 次启动，{losses} 次在第一章自然阵亡。各次都观察到相同的开局头骨搭配。现有证据不能把失利归到某个优化开关。",'key')
        t+=detail('三个程序下的首次接敌和受伤',tb(['天赋','程序','末房间','首次战斗序号','前千次决定受伤','对应冲刺边沿'],table)+
                 line('两组各有两个重复，按第一条和第 1,000 条可用战斗观察之前的累计受伤差计算。按键边沿不等于有效闪避。','caption'))
    b.add('mirror','最高难度的边界观察',t)
def response(b,key,contrast):
    z=b.get('核验/'+key+'.json')['cases'];a=b.get('核验/'+contrast+'.json')
    kinds={'same':('两项相同','neutral'),'keep':('保留更有利','gain'),'omit':('移除更有利','loss'),
         'less_harm_less_gross':('少受伤，进度伤害也少','trade'),
         'more_harm_more_gross':('多受伤，进度伤害也多','trade')}
    rows=[];strips=[];found={}
    for case,v in z.items():
        p=a['metadata'][case];title=f"第 {p['chapter']} 章 · "+('普通'if p['difficulty']<0 else'魔镜 10')
        bar='';s=[];stop=0
        for left,right,status in v['bands']:
            if left!=stop+1 or right<left:raise ValueError('noncontiguous horizons')
            label,style=kinds[status];found[status]=(label,style);stop=right
            bar+=f'<i class="period-{style}" style="width:{(right-left+1)*100/180:.6f}%"></i>'
            s.append(f'{left}–{right} {label}')
        if stop!=180:raise ValueError('incomplete response')
        strips.append(f'<div class="windowTitle">{esc(title)}</div><div class="outlook" aria-hidden="true">{bar}</div>'+
                      line('　'.join(s),'caption'))
        def score(h):
            q=v['curve'][h-1]
            return f"{q['avoided']:+.0f} / {q['gross']:+.0f}"
        rows.append([title,*[score(h)for h in (12,24,60,180)]])
    if not rows:return
    legends=''.join(f'<span><i class="period-{color}"></i>{name}</span>'for code,(name,color)in kinds.items()if code in found)
    text=line('保留冲刺相对移除冲刺。每条横轴从动作后的第 1 个控制到第 180 个控制。两项都不更差且至少一项更好时标为更有利。')
    text+=f'<div class="workkey">{legends}</div>'+''.join(strips)
    text+=tb(['通过重复核验的入口','12 个控制','24 个控制','60 个控制','180 个控制'],rows)
    text+=line('每格左边是少受的伤害，右边是进度伤害差。两个数都越大越有利。只取通过 180 个控制的三组，逐时刻分析是补充观察。进度伤害可能含非玩家来源。','caption')
    b.add('horizon','只看前 60 个控制会漏掉什么',text)

def shifted_presses(b,key,contrast):
    z=b.get('核验/'+key+'.json');a=b.get('核验/'+contrast+'.json')
    rows=[]
    for case,v in z['series'].items():
        p=a['metadata'][case];title=f"第 {p['chapter']} 章 · "+('普通'if p['difficulty']<0 else'魔镜 10')
        for d,w in sorted(v['groups'].items(),key=lambda x:int(x[0])):
            short=w['scores']['60'];long=w['scores']['180']
            def show(x):
                if not x['accepted']:return '未通过'
                if int(d)==0:return '对照'
                m=x['difference']
                return f"{m['avoided']:+.0f} / {m['gross']:+.0f}"
            acted=sum(r['action']is True for r in w['timing'])
            rows.append([title,f'{int(d):+d}'if int(d)else'原始',f'{acted}/2',show(short),show(long)])
    if not rows:return
    text=line(f"共有 {z['trials']} 条新重放，按键移动 3 或 6 个控制时刻。角色是否进入冲刺按之后三个动作前状态单独检查。")
    text+=tb(['入口','移动量','看到冲刺','60 个控制','180 个控制'],rows)
    text+=line('负值为提前，正值为推后。两项差值都相对于重新实测的原时机，依次为少受伤害与进度伤害变化。后续所有其他输入保持原样。不能据此给首领设置固定的闪避偏移。','caption')
    b.add('timing','提前或推后一次冲刺',text)
def availability(b,key):
    a=b.get('核验/'+key+'.json');c=a['totals'];calls=c.get('comparisons_next_dash',0)
    eligible=sum(row.get('edge')is not None for row in a['selection'].values())
    complete=len(a['results'])
    text=line(f"未参与发现现象的 {c['origins']} 个首领起点中，{eligible} 个出现登记条件，{complete} 个有全部六条重放，{c.get('matched',0)} 个通过未干预参考与两种时机的完整复核。重复不增加独立起点数。")
    if calls:
        text+=tb(['判断方法','比较数','下一状态预测不符','之后三个状态预测不符'],[
           ['只看冷却归零',calls,c['cooldown_errors_next_dash'],c['cooldown_errors_within_three']],
           ['读取当前冲刺可用标志',calls,c['ready_errors_next_dash'],c['ready_errors_within_three']]])
    entries=[]
    for case,profile in sorted(a['profiles'].items()):
        x=a['results'].get(case)
        label=('缺少重复'if a['selection'][case].get('edge')is not None else'无合格事件')if x is None else'未匹配'if x['issues']else'已匹配'
        def state(name):
            if not x:return '—'
            v=x['states'][name]
            if not v:return '记录不足'
            return '下次更新'if v['next_dash']else'三次之内'if v['within_three']else'三次未见'
        entries.append([profile['stage'],'普通'if profile['mirror']==-1 else '魔镜 '+str(profile['mirror']),
            '零'if profile['traits']=='none'else'满',label,state('before'),state('ready')])
    text+=detail('按真实触发位置查看',tb(['章节','模式','魔女天赋','资格','前一次按','刚恢复时按'],entries))
    text+=line('只选冷却连续为零、动作从不可用变成可用的时刻。两个预测只涉及能否发动，无法回答应不应该冲刺或最终是否无伤。未匹配的案例不参与预测计数。','caption')
    b.add('availability','冷却归零时，冲刺一定能发动吗',text)
def incident(b,name):
    z=b.get('核验/'+name+'.json')
    q=z['interruption'];v=q['series'][q['first_warning']]
    t=line(f"某次新起点的第 47 个重放在进入可控状态前中断。启动前可提交余量 {q['starting']:,} MiB，首次压力保护时 {v['available']:,} MiB，最低 {q['minimum']:,} MiB。未发送控制，等待退出未果后只强制结束了该私有客户端。",'key')
    t+=line('中断时 60 个预留窗口里有 46 个完成，42 个属于有完整重复的 7 个入口。另有 1 次启动未就绪及 13 个未启动窗口。保留这一时点的证据，无论是否继续研究都有一次受保护退出。')
    t+=detail('额外留量和可执行工作之间的关系',tb(['另留 MiB','历史单路预检','仍能启动','将被推迟','其中曾有压力'],[
              [x['extra'],x['snapshots'],x['would_start'],x['deferred'],len(x['prior_reserve_alerts_deferred'])]for x in z['review']])+
              line('同一批历史记录的事后判断。多留余量也会推迟部分原本正常的启动。没有降低保护线或改变系统分页。','caption'))
    b.add('burst','为什么需要实时保护',t)

def interrupted_inventory(b,cost,summary):
    x=b.get('成本/'+cost+'/summary.json');z=b.get('核验/'+summary+'.json')['totals']
    t=line(f"在本次保护中断的统计时点，累计 {x['closed']:,} 条工作，{z['admissions']:,} 个准入客户端，{z['clean_exits']:,} 个正常退出。另有 {z['forcibly_ended']} 次保护性强制退出。")
    t+=line(f"原件或存档保护警报共 {z['save_or_binary_alerts']} 次。历史上有 {z['gaps_over_two_seconds']} 次工作出现超过两秒的监测间隔。该累计数已包含此前的工程试验。")
    t+=line('本版尚未包含最后一组未执行的控制窗口，亦不把尚未完成的全量原始文件复核计入。完整文件指纹与各项专门核查请见下方数据来源。','caption')
    b.add('accounting','中断时点的累计记录',t)

def recovery(b,name):
    data=b.get('核验/'+name+'.json')
    first,immediate,last=data['history'];d=data['difference'];rest=data['completed']
    t=line(f"两项获授权的服务操作后，系统已提交量从 {first['committedMiB']/1024:.2f} 降到 {last['committedMiB']/1024:.2f} GiB。可提交余量增加 {d['commitFreeMiB']/1024:.2f} GiB，物理可用量增加 {d['availableMiB']/1024:.2f} GiB。",'key')
    rows=[]
    for k,label in [('availableMiB','可用物理 MiB'),('committedMiB','已提交 MiB'),('commitLimitMiB','提交上限 MiB'),
                    ('commitFreeMiB','可提交 MiB'),('processObjects','进程对象数'),('threadObjects','线程对象数'),('running','进程清单条目'),('CfreeMiB','系统盘可用 MiB')]:
        rows.append([label,*[f"{r[k]:,.0f}"for r in data['history']]])
    t+=tb(['系统读数','操作前','约 4 秒后','约 26 秒后'],rows)
    t+=line(f"远控后台服务停止，Windows 存储服务重启，启动设置未改。后台其他负载也在变动，不能把总变化归给单个服务。另一次安装包和缓存清理即时增加 {data['cleanup']['reclaimedBytes']/2**30:.2f} GiB，单独核算。",'caption')
    t+=line(f"原分配中未执行的 {rest['additional']} 条补入独立队列，新增 {rest['added']:,} 个控制。与原队列合并后完成 {rest['replayed']} 条重放、{rest['frames']:,} 个控制，仍保留一次未就绪中断。补充执行的系统最低可提交量为 {rest['minimumCommit']:,} MiB。")
    b.add('recovery','系统余量恢复和原任务补足',t)

def cold_width(b,names,expanded=None):
    files=[b.get('核验/'+k+'.json')for k in names]
    audit=files[-1];tested=files[:-1]
    if any(q['phase']not in ('fixed','auto','long')for q in tested):raise ValueError('unknown scaling study')
    if len({q['program']for q in tested})!=1:raise ValueError('different clients')
    rates=audit['means']['rates'];total=audit['means']['overall'];view=[];load=[];cost=[];matches=0;holds=0
    for evidence in tested:
        phase=evidence['phase'];holds+=len(evidence['blocked'])
        if phase=='fixed':
            if not all(q['aligned']for q in evidence['pairs']):raise ValueError('unconfirmed fixed baseline')
            matches+=len(evidence['pairs'])
        for case,group in evidence['statistics'].items():
            title={'tree':'树人重放','castle':'普通长段'if phase=='long'else'普通短段','mirror':'魔镜 10 短段'}[case]
            for n,z in sorted(group.items()):
                q=rates[phase+'_'+case][n]
                rows=[x for x in evidence['reports']if x['case']==case and str(x['n'])==n]
                if not rows or z['problems']or q['runs']!=len(rows):raise ValueError('cohort coverage')
                view.append([title,n,f"{z['inputs']:,}",number(z['control_hz']),number(z['combat_hz'])if phase!='fixed'else'不适用',
                         number(z['combat_inclusive'])if phase!='fixed'else'不适用',f"{z['efficiency']:.1%}"])
                load.append([title,n,number(z['live_peak']),f"{z['min_commit']:,}",f"{z['min_ram']:,}",f"{z['overlap']:.1%}",f"{z['cpu']:.2f}",
                    f"{z['mean']/1000:.2f}",f"{z['p95']/1000:.2f}",f"{z['p99']/1000:.2f}"])
                cost.append([title,n,z['clients'],sum(x['terminals'].get('death',0)for x in rows),
                     sum(sum(x['events'].values())for x in rows),number(z['inclusive_hz']),f"{z['real_progress']:.2f}×",
                     f"{q['dispatch']:.3f}×"if q['dispatch']is not None else'不适用'])
    t=line(f"按可用战斗样本计，普通短段双路为单路的 {rates['auto_castle']['2']['combat']:.2f} 倍，魔镜 10 短段为 {rates['auto_mirror']['2']['combat']:.2f} 倍。每档分别测两次。",'lead')
    t+=tb(['条件','路数','控制总数','控制/秒','战斗/秒','含启停战斗/秒','控制扩展效率'],view)
    t+=line(f"共 {total['groups']} 个已启动的对照组、{total['clients']} 个客户端、{total['controls']:,} 个实际输入。{matches} 个固定输入配对共享同一场景，已核查的按键、随机数、物理步、策略建议与核心状态相同。另有 {holds} 组计划因资源或前置资格未获启动。",'caption')
    if expanded:
        extra=b.get('核验/'+expanded+'.json')['evidence']
        parts=extra['pairs'];different=sum(v['additional']['inputRepeat']>0 for v in parts)
        if not len(parts)==matches or not all(v['original']['aligned']for v in parts):raise ValueError('extended scope')
        t+=line(f"加入输入库的长按重复标志后，{different}/{matches} 个配对存在分歧。按下与松开仍一致，两份单路之间也能见到标志差异。不能用原来较窄的投影证明全状态相同。",'key')
    t+=detail('检查延迟、各进程同时处于采样的比例和系统余量',tb(
         ['条件','路数','合计私有峰值','最低可提交','最低物理可用','并行时间','CPU 秒/万输入','均值','P95','P99'],load)+
         line('内存以 MiB 为单位，同时采样的私有峰值按最大值报告。延迟是控制间隔的毫秒数。速率、CPU 和间隔统计按两轮取几何均值。','caption'))
    t+=detail('启动与主动采样时间的区别',tb(['条件','路数','客户端','自然死亡','原生日志异常','含启停控制/秒','合计游戏倍速','再计准入的战斗样本比'],cost)+
         line('同一批按共同现实时间计量。含启停覆盖客户端的整个生命周期。最后一列再计入该次等待资源准入和启动器，未计独立复核、被拒绝的分配与人工工作。合计游戏倍速是所有游戏时间增量之和除以活动跨度。','caption'))
    t+=line('重复起点和不同的提前终局会影响估计。只有所列场景通过了相应核查，未测试的更高宽度不参与最优配置选择。')
    b.add('parallel','当前配置的独立进程复验',t)

def held_clocks(b,old,new):
    x=b.get('核验/'+old+'.json');y=b.get('核验/'+new+'.json')
    methods=x['methods'];base=methods['primary']
    text=line(f"此前 60 条启动成功的重放中，有 {x['prefix']['mismatch']} 条在干预前或未干预窗口里出现了重复标记差异，共 {x['prefix']['different']} 个时刻。十个入口中只有 {x['case_counts']['only_repeat']} 个的失败局限在这一项。")
    text+=detail('同一批真实输入，不同时间运算的预测误差',tb(['计时假设','实际重复键次','预测重复键次','判断不符'],[
       [name,base['repeated'],methods[k]['predicted'],methods[k]['conflicts']]for k,name in [('primary','末端舍入，含等号'),('intermediate','经过时间先舍入'),('alternate_clock','非缩放时钟起点'),('strict','恰好等于时不触发')]])+
       line('原始输入加上六十次重放，错误按键次计。离线预测不改变旧结论。','caption'))
    rows=[]
    for k,label in [('local','本次起点'),('recorded','来源起点')]:
        z=y['totals'][k]
        rows.append([label,z['runs'],f"{z['frames']:,}",z['check_fails'],z['different'],z['repeat_drift'],z['reference_pair_accepted'],z['focus_accepted']])
    text+=tb(['实机长按时钟','新进程','控制','核验异常','标记分歧轨迹','分歧时刻','原带配对通过','两例干预通过'],rows)
    text+=line('只在隔离重放中调整长按计时的起点。输入库继续计算所有截止时刻与触发标志。原带配对以十个入口为分母，干预以事前已知的两个困难入口为分母。这些入口和前期诊断重叠。','caption')
    text+=line('这项检查不能代替随机数、场景、敌人与执行顺序等其他一致性检查，也没有改变当前自主玩家的动作或正式训练环境。')
    b.add('repeat','长按为何可能差一个控制时刻',text)

def log_boundaries(b,prior,new):
    reference=b.get('核验/'+prior+'.json');current=b.get('核验/'+new+'.json')
    old=reference['counts']['totals']
    labels={'earlier':'发现组','marked':'带退出标记'}
    rows=[]
    for name,v in current['data'].items():
        for which,title in [('single','单路'),('dual','双路')]:
            data=v[which];q=data['totals']
            def amount(k):
                return data['boundaries'].get(k,0)if q.get('marked')and q['marked']==q['clients']else'未标记'
            if q.get('clients',0):
                rows.append([labels[name]+title,q['clients'],q['ability'],q['platform'],amount('before_close'),amount('between'),amount('after_quit_marker')])
            else:rows.append([labels[name]+title,'未启动','—','—','—','—','—'])
    text=line(f"历史扫描包括 {old['clients']} 个自主进程。{old['clients_affected']} 个进程的日志中出现过精华组件停用时的异常。历史范围包含最初的发现组，不能和下表累加。")
    text+=tb(['同一普通入口','进程','精华停用','平台初始化','退出指令前','两标记之间','调用前标记之后'],rows)
    text+=line('后面三列只统计前两类异常。控制器收到退出命令后写第一条标记，调用游戏退出接口前写第二条。记录顺序只对加了标记的进程成立，不足以确定报错根因、旧记录发生时刻或是否影响玩家。','caption')
    if not current['valid']:
        text+=line('原计划六个独立进程未取得全部有效标记，部分观察只支持对应日志的判断。','caption')
    b.add('shutdown','日志末尾的两类异常',text)
def rotation_test(b,fixed,live):
    x=b.get('核验/'+fixed+'.json');y=b.get('核验/'+live+'.json')
    if not x['qualified']or x['phase']!='fixed'or y['phase']!='auto':raise ValueError('queue prerequisite')
    names={'group':'两次都等齐','immediate':'只等上一组结束','independent':'各路独立接续'}
    data=y['by_variant'];rows=[];r=[]
    for name,label in names.items():
        v=data[name];a=x['by_variant'][name]
        rows.append([label,number(a['controlled_hz']),number(v['controlled_hz']),number(v['usable_hz']),
             number(v['cpu_total_10k']),number(v['max_private']),v['deaths']])
        for i,h in enumerate(t for t in y['records']if t['variant']==name):
            r.append([label,i+1,h['inputs'],h['usable'],number(h['wall']),number(h['summary']['occupancy'][0]),
                number(h['summary']['occupancy'][1]),number(h['summary']['occupancy'][2]),number(h['usable_hz'])])
    t=line('固定两路，每路连续交付三份独立的冷启动游戏。先测相同的树人脚本，再测魔镜 10 真实自主控制。按本组资源准入开始到全部客户端退出计时，含启动、等待和记录整理。')
    t+=tb(['调度条件','重放控制/秒','自主控制/秒','自主战斗/秒','CPU 秒/万输入','合计峰值 MiB','自然死亡'],rows)
    t+=detail('每次自主测量与不同并行状态的秒数',tb(['条件','轮','输入','战斗','全部秒','零路','一路','两路','战斗/秒'],r)+
        line('零路、一路、两路以首次活动到最后回复的区间为分母。全部秒还包括首次启动前和最后回复后的工作。','caption'))
    v=data['independent']['vs_immediate']
    t+=line(f"去掉等待上一组结束的限制，按战斗观察率两轮相对变化依次为 {pct(v['measured'][0]-1)} 和 {pct(v['measured'][1]-1)}。几何平均变化为 {pct(v['ratio']-1)}。")
    t+=line('工作组只在同一入口下各重复两次，终点和难度经历不同。没有重复使用仍在运行的游戏状态，没有改变角色决策或补回自然死亡后的缺失时长。','caption')
    b.add('handoffs','能否利用一路先结束后的空档',t)
def additional_width(b,checks,names):
    q=b.get('核验/'+checks+'.json');f=q['findings']
    reports=[b.get('核验/'+v+'.json')for v in names]
    t=line('决策依据为独立时钟试验已记录的 56 次单路启动。其中最后 12 次的每个读数须持续符合后续自主任务的所有额外余量要求。通过才进行一次额外的独立准入检查。')
    rows=[]
    for k,z in sorted(f['overall'].items()):
        a=f['tail'][k]
        rows.append([k,z['qualified'],a['qualified'],number(a['median_margin']),'通过'if a['possible']else'不足'])
    t+=tb(['候选宽度','全组中可行次数','最后 12 次中可行','近期额外提交余量中位 MiB','后缀判断'],rows)
    t+=line(f"最近窗口共约 {f['recent']['duration']:.1f} 秒，最低可提交 {f['recent']['available']['low']:,} MiB。这里按已观察的启动窗口重新计算资格，未将其解释为实际吞吐。",'caption')
    if reports:
        entries=[]
        for doc in reports:
            for k,states in doc['statistics'].items():
                for n,z in sorted(states.items()):
                    label='树人重放'if k=='tree'else'魔镜 10'if k=='mirror'else'普通长段'if doc['phase']=='long'else'普通短段'
                    entries.append([label,n,z['runs'],number(z['control_hz']),number(z['combat_hz'])if k!='tree'else'不适用',
                        f"{z['efficiency']:.1%}"if z['efficiency']else'无对照',number(z['live_peak']),z['min_commit']])
        if entries:t+=tb(['独立追加','路数','组数','控制/秒','战斗/秒','控制扩展效率','合计峰值 MiB','最低可提交 MiB'],entries)
        t+=line('附加对照只使用同时期的单路读数，缺少完整重复的档位不参与推荐。','caption')
    b.add('larger','增加进程需要多大的稳定余量',t)

def directional(b,static,history,result,gate=None):
    a=b.get('核验/'+static+'.json')['views']['managed'];x=b.get('核验/'+history+'.json')['conditions']
    measurements=b.get('核验/'+result+'.json')
    direct=a['outside_library'].get('repeat',0);double=a['outside_library'].get('double',0)
    content=line(f"对 {len(a['hashes'])} 个游戏托管程序集的 {sum(a['methods'].values()):,} 个方法体做只读查找。输入库之外，直接引用长按重复标志的有 {direct} 处，引用双击标志的有 {double} 处。方向双击属性在动作处理方法中被引用。静态查找无法证明运行时一定会读。")
    samples=[]
    for key,title in [('fixed_tree','树人重放'),('auto_castle','普通短段'),('auto_mirror','魔镜 10 短段'),('long_castle','普通长段')]:
        z=x[key]['counts']
        samples.append([title,z['pairs'],z['at30'],z['at30_double'],z['possible']])
    content+=detail('寻找对实际起始读数敏感的左右方向按键',tb(['历史组','相邻按下对','间隔 30 次控制','其中属于双击','换起点可能翻转'],samples)+
        line('每次将同组别其他进程的起点代入实际控制，未改写游戏。左右方向计时和上面的长按重复是两条不同路径。','caption'))
    rows=[]
    for r in measurements['records']:
        if not r['target']:continue
        v=r['target'];q=v['consumption']
        rows.append(['来源'if r['role']=='reference'else'另一实测起点',f"{v['elapsed']:.9f}",'是'if v['double']else'否',q.get('calls',0),q.get('true',0)])
    if rows:content+=tb(['计时起点','两次按下相隔秒数','原生双击','该标记被读取次数','其中为真'],rows)
    readers=[]
    for key,title in [('fixed','新重放'),('castle','普通自主'),('mirror','魔镜 10 自主')]:
        v=measurements['reports'].get(key)
        if not v:continue
        readers.append([title,v['processes'],v['inputs'],v.get('flagged',0),v.get('flagged_with_read',0),v.get('calls',0),v.get('positive',0),v.get('conflicts',0)])
    if readers:content+=tb(['组别','进程','控制','方向双击','其中有读取','实际调用','其中为真','与标记不符'],readers)
    content+=line('同一个按键可能被多个动作重复查询。查询返回真不证明角色执行了动作。新重放的观测不能补出原始记录中没有保存的程序调用。','caption')
    if gate:
        q=b.get('核验/'+gate+'.json')
        header=q['totals']
        content+=line(f"另做四个新进程，直接观察方向键冲刺的前置选项。累计 {header['controls']:,} 个控制，动作代码读取选项 {header.get('calls',0):,} 次，其中 {header.get('positive',0):,} 次返回开启。方向双击的两个后续读取点合计 {header['action_reads']:,} 次。")
        content+=detail('每份前置选项复核记录',tb(['条件','控制','选项读取','返回开启','出现双击标志','动作读取'],[
            [dict(reference='来源起点',alternate='另一实测起点').get(r['role'],'普通自主'if r['case']=='castle'else'魔镜 10 自主'),
             r['frames'],r['counts'].get('calls',0),r['counts'].get('positive',0),r['reads'].get('flagged',0),r['reads'].get('calls',0)]for r in q['observations']])+
            line('以上是额外四次实测。没有调整设置或输入，不能据此判断用户存档中的选择或启用该选项后的行为。','caption'))
    b.add('direct-read','角色动作实际读取了哪些双击标记',content)

def fixed_queue(b,source,clock,keys):
    x=b.get('核验/'+source+'.json');q=b.get('核验/'+clock+'.json');test=b.get('核验/'+keys+'.json')['evidence']
    if x['phase']!='fixed'or not x['qualified']or max(q['peaks'].values())!=2:raise ValueError('queue integrity')
    names={'group':'两次都等齐','immediate':'只等上轮完成','independent':'各路独立接续'}
    rows=[]
    for name,title in names.items():
        values=x['by_variant'][name];cost=q['totals'][name]
        rows.append([title,values['admitted'],number(values['controlled_hz']),number(cost['zero_active']),number(cost['one_active']),
                     number(cost['both_active']),cost['windows'],number(values['max_private'])])
    data=tb(['固定短段','启动数','控制/秒','无控制秒','一路秒','两路秒','接续窗口','合计峰值 MiB'],rows)
    data+=line('每种方式做两组，每组 6 个私有进程先后退出，同一时刻最多两路。共同实测时间包括资源准入、进程创建、等待和关停，离线复核另计。无控制和活动秒数合计为两次测量之和。','caption')
    pairs=[r for r in test['pairs']if r['a']>=6]
    if len(pairs)!=630:raise ValueError('supplementary pairs')
    drift=sum(r['additional']['inputRepeat']>0 for r in pairs)
    change=x['by_variant']['independent']['vs_immediate']
    data+=line(f"先结束先接下一项，在树人同输入上的速率相对只等待上轮结束变化 {pct(change['ratio']-1)}。36 个进程的 {len(pairs)} 个配对中，{drift} 个在额外观察的长按标记上不一致。配对共享进程。")
    data+=line('以上为首次完整的短段测量，只测了相同控制长度。后续若改动资源测量等待时间，须另列新版本，不直接拼接速率。')
    b.add('cold-queue','短工作之间的等待成本',data)
def host_followup(b,label):
    v=b.get('核验/'+label+'.json');rows=[]
    for r in v['windows']:
        state=r['service']
        rows.append([round(r['elapsed_seconds']/60),f"{r['commitFreeMiB']/1024:.2f}",f"{r['availableMiB']/1024:.2f}",
              f"{r['CfreeMiB']/1024:.2f}",r['processObjects'],r['running'],f"{state['StorSvc']['privateMiB']:.2f}"])
    data=tb(['约过了几分钟','可提交 GiB','物理可用 GiB','系统盘可用 GiB','进程对象','进程清单','存储服务 MiB'],rows)
    data+=line('主机读数还包含当时用户应用、实验及其他服务。存储服务一栏是服务所在进程的私有量。几次读数不能证明长期无增长。','caption')
    b.add('host-followup','服务恢复后的两次复查',data)

def intake_checks(b,case,first,live=None,interruption=None):
    old=b.get('核验/'+case+'.json');x=old['interruption'];r=x['measure']
    target=x['base']['commit']+2*x['base']['instance']+1408
    t=line(f"一次双路自主试验在第二个进程启动前被拦截。第一路已到入口，完成控制数为 {x['confirmed']}，正常退出。旧系统读数和同伴私有量相加为 {number(r['original'])} MiB，距额外要求少 {number(target-r['original'])} MiB。",'key')
    t+=tb(['观察','相对时间 毫秒','可提交 MiB','已用私有 MiB','调整后 MiB'],[
       ['之前',number(r['first']['offset']*1000),r['first']['total'],number(sum(r['first']['private'])),number(r['first']['adjusted'])],
       ['拒绝',0,x['host'],number(sum(x['peers'])),number(r['original'])],
       ['之后',number(r['second']['offset']*1000),r['second']['total'],number(sum(r['second']['private'])),number(r['second']['adjusted'])]])
    t+=line('调整后数值只在原预约范围内计入已有实例的私有量，避免同一份承诺算两次。此前的两侧值不能证明中间一定合格。旧准入决定保留。','caption')
    t+=line('新检查在系统读数前后分别读取同一批存活进程，按两侧较小的私有量向下取整。连续两次满足原保护要求才能启动。采样跨度过大、成员变化或附加预约不足都需要等待或停止。')
    if interruption:
        g=b.get('核验/'+interruption+'.json');p=g['totals'];event=g['trigger']
        t+=line(f"第一版双侧检查有 {p['prior_clients']+p['tail_clients']} 个已完成的进程，另 {p['not_admitted']} 个没有创建进程。一次新增 CPU 读数与前次标签相距约 {event['recorded_elapsed_ms']:.3f} 毫秒，从 {event['before']:.1f}% 变到 {event['after']:.1f}%，导致拒绝。不能用这个短窗口推断持续负载。")
        t+=line('本表采用独立的新版本。每次 CPU 观察前至少留出四分之一秒，内存则保持紧邻取样。不同版本的数值不合并。','caption')
    rows=[]
    for key,title in [(first,'树人同输入'),(live,'魔镜 10 自主')]:
        if not key:continue
        q=b.get('核验/'+key+'.json')['metrics'];c=q['totals']
        rows.append([title,c['clients'],c['windows'],number(q['bracket_us']['median']),number(q['bracket_us']['p99']),
              c['original_deferred'],c['extra_client'],number(q['lowest_consecutive_commit_margin'])])
    t+=tb(['复核','进程','新观察','跨度中位 μs','P99 μs','原余量不够','需追加观察','通过后最低余量 MiB'],rows)
    t+=line('最后一列从全机可提交量中扣除了系统保留、额外余量和未兑现的进程预约。原余量与新读数的变化还可能受到其他负载和时间变化影响。','caption')
    b.add('admission','把同一笔内存预约的读数放在一起',t)

def timing_recovery(b,source):
    z=b.get('核验/'+source+'.json');v=z['factors'];c=v['totals'];x=z['interrupted']
    labels={'group':'两次都等齐','immediate':'只等上轮结束','independent':'各路独立接续'}
    t=line(f"魔镜 10 实际开始 {c['started']}/{c['planned']} 个独立客户端，包含一次资源中断。{c['timed_groups']} 个连续完整工作组可以核对速度。分开的第 4 组保留实际输入，未给出跨暂停的批次速率。",'key')
    rows=[];latency=[]
    for i,(r,clock) in enumerate(zip(z['observed'],z['timing'],strict=True)):
        no=i+1 if i<3 else i+2
        rows.append([no,labels[r['variant']],f"{r['inputs']:,}",f"{r['usable']:,}",r['outcomes'].get('death',0),
                     number(r['wall']),number(r['usable_hz'])])
        latency.append([no,number(r['cpu_total_10k']),number(100*r['active']/r['wall']),number(clock['both_active']),number(clock['one_active']),
           number(r['p95']/1000),number(r['p99']/1000),number(r['resource']['sum_private_peak_observed']),f"{r['resource']['minimum']['available']:,}"])
    t+=tb(['组次','方式','控制','有效观察','阵亡','总秒数','战斗观察/秒'],rows)
    t+=line('每个完整组两路，各依次启动三份独立进程。总秒数含本组的准入、启动、接续、退出和凭证写出，不含之后的离线复算。实际控制不补齐。','caption')
    t+=detail('完整组成本与并行时段',tb(['组次','CPU 秒/万输入','活动跨度 %','两路秒','单路秒','P95 ms','P99 ms','私有峰值 MiB','最低可提交 MiB'],latency)+
        line('活动跨度是从第一条控制至最后回复的区间，中间可能有零路活动。CPU 秒来自资源监测，是下界。','caption'))
    s=x['active_before_exit']
    t+=line(f"中断时已经执行 {s['inputs']:,} 个控制，观察到 {s['eligible']:,} 个战斗时刻。另一条路径的 {x['samples']} 次系统读数均未达到额外预约要求。实际退出正常，缺失最后的终态包。")
    if z['remaining']:
        u=z['remaining']
        t+=line(f"该组的另外 {len(u['parts'])} 个未启动位置在恢复后执行，实际输入 {u['inputs']:,}，战斗观察 {u['usable']:,}。早先已执行的部分没有重跑。")
    t+=line(f"所有这批实际执行的控制共 {c['controls_including_partial']:,} 个，含中断部分。未启动 {c['not_started']} 个，技术中断 {c['partial']} 个。")
    meaning={'independent / group':'独立接续比两次都等齐','immediate / group':'只等上轮比两次都等齐','independent / immediate':'独立接续比只等上轮'}
    effect=[]
    for scope,report in [('第一轮',v['first_order']),('两轮',v.get('two_orders'))]:
        if not report:continue
        for k,m in report.items():
            effect.append([scope,meaning[k],*[pct(m[tag]-1)if m[tag]is not None else'无比值'for tag in ('fraction','lane_hz','concurrency','usable_hz')]])
    t+=detail('每秒有效观察数为何变化',tb(['范围','比较','有效占比','单路控制率','平均活动路数','战斗观察率'],effect)+
        line('每秒有效观察数等于有效观察数除以输入数，再乘以每个活动进程秒的控制数、平均活动路数。三个比值相乘。第一轮可以同时比较三种方式，第二轮不把被中断的组当成完整对照。','caption'))
    b.add('handoffs','提前结束的自主片段如何影响吞吐',t)
