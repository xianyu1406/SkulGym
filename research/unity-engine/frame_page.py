"""Offline Chinese research note. Only checked, de-identified tables. No network or JS."""
from pathlib import Path
import hashlib,json,html,sys,math,statistics
from datetime import date
from native_capacity_export import reconstruct
from pure_result import pair
from time_bands import balanced
from capacity_choice import choose

HOME=Path(__file__).resolve().parent/'matched-results'
def must(x,why):
    if not x:raise ValueError(why)
def fmt(z):return f'{z:,.0f}'
def change(rate):return f'{100*(rate-1):+.1f}%'
def row(items):
    return '<tr>'+''.join('<td>'+str(x)+'</td>'for x in items)+'</tr>'
def table(head,body):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+x+'</th>'for x in head)+'</tr></thead><tbody>'+''.join(body)+'</tbody></table></div>'
def chart(rows,field,title,color):
    vals=[r[field]for r in rows];upper=max(vals)
    parts=['<figure><figcaption>'+title+'<small>逻辑帧 / 秒</small></figcaption>']
    for v in rows:
        size=round(v[field]*100/upper,3)
        parts.append(f'<div class="bar"><span>{v["width"]} 路</span><i><b style="width:{size}%;background:{color}"></b></i><strong>{fmt(v[field])}</strong></div>')
    return ''.join(parts)+'</figure>'
def make():
    sources={}
    def data(name):
        p=HOME/name;sources[name]=hashlib.sha256(p.read_bytes()).hexdigest()
        return json.loads(p.read_bytes())
    def configurations(tag):
        size=data('native-width-'+tag+'26.json')
        records=reconstruct(size['batches']);must(records==size['stats'],'reconstruction')
        return size['batches'],sorted(records.values(),key=lambda r:r['width'])
    all_jobs,all_rows=configurations('eight')
    limited,subset=configurations('top')
    staged,early=configurations('stagger')
    must({q['trial']for q in limited}.issubset({r['trial']for r in all_jobs}),'sample identity')
    must(not {q['trial']for q in staged}&{r['trial']for r in all_jobs},'separate')
    options=[dict(v,depth=depth,qualified=True)for depth,x in [(1,all_rows),(2,early)]for v in x]
    best=choose(options,'throughput',8)['choice'];short=choose(options,'cold',8)['choice']
    shots=data('no-planner26.json')['panels']
    checks=[pair(g)for g in shots];must(all(q==s['observed']and q['comparable']for q,s in zip(checks,shots)),'fixed exposures')
    dose=data('image-intervals26.json');bands=[balanced(v['periods'],dose['size'])for v in dose['pairs']]
    must(all(r==v['expected']and v['match']and sum(v['omitted'])==v['eligible']for r,v in zip(bands,dose['pairs'])),'coverage')
    gain=[v['rate_ratio']for v in bands];active=sum(v['frames']for v in all_rows)
    begins=sum(v['clients']for v in all_rows);a,b=subset[-2:]
    scope='无图形设备 · 固定按键 · 玩家决策关闭'
    detail=[]
    for q,measured in zip(shots,checks):
        x=measured['base'];y=measured['variant'];r=q['runs']
        labels=[next(v['actual']for v in r if v['group']==k)for k in (0,1)]
        detail.append(row(['勇者'if q['case']=='hero'else'树人',fmt(q['n']),f'{labels[0]} → {labels[1]}',fmt(x['hz']),fmt(y['hz']),
            f'{measured["gain"]*100:+.1f}%',f'{-measured["wall_reduction"]*100:+.1f}%']))
    body=['<header><div class="top"><span>SKULGYM　 /　 引擎研究</span><span>2026 年 12 月 26 日　·　实机复验</span></div>',
       '<h1>原版引擎能快多少？</h1><p>'+scope+'</p>',
       '<p class="dek">同一场战斗每秒推进多少个真实逻辑帧，与多场战斗一共交付多少个逻辑帧，分开测量。</p></header>',
       '<main><aside><div><strong>1 个</strong>Unity 作业线程<br><small>本轮单实例比较的起点</small></div>',
       f'<div><strong>{best["width"]} 路</strong>持续任务的候选<br><small>历史合计 {fmt(best["active_hz"])} 帧/秒</small></div>',
       f'<div><strong>{short["width"]} 路</strong>频繁重启的候选<br><small>最多同时加载 {short["depth"]} 个标题</small></div></aside>',
       '<section><h2>01　单进程原版循环</h2>',
       '<p>只改变 Unity 作业线程数量。其余运行条件和操作带保持相同。每次初始设置各两份，按正反顺序启动。在两两对比输入、物理和核心状态相同后计算速率。</p>',
       table(['战斗','每次逻辑帧','作业线程','原帧/秒','新帧/秒','吞吐变化','耗时变化'],detail),
       '<p class="note">默认 31 个工作线程改为 1 个是早期已有措施。继续加到 2 个，两个入口都变慢。这里的帧数不代表显示器每秒呈现的画面数。</p></section>',
       '<section><h2>02　并发与实际交付</h2>',
       f'<p>树人战每次执行 6,000 帧。{begins} 个完整冷启动合计 {fmt(active)} 个逻辑帧。每一批从第一条输入计时到末次回复，按实际共同时间计算。下图两项分别使用独立刻度。</p>',
       '<div class="plots">',chart(all_rows,'active_hz','活跃区间总帧速','#176355'),chart(all_rows,'cold_hz','含启动退出总帧速','#48649b'),'</div>',
       '<p>单独查看同一时段的六批。顺序为 6、8、7、7、8、6，已包含于上面总数。</p>',
       table(['进程','同时活跃','活跃总帧/秒','含启停帧/秒','CPU 秒/万帧','P99 毫秒','合计峰值 GiB'],[
              row([x['width'],f"{100*x['all_active']:.1f}%",fmt(x['active_hz']),fmt(x['cold_hz']),f"{x['cpu10k']:.2f}",
                   f"{x['p99']/1000:.2f}",f"{x['group_private']/1024:.2f}"])for x in subset]),
       f'<p class="note">七路到八路，活跃吞吐 {change(b["active_hz"]/a["active_hz"])}，每万帧 CPU 成本 {change(b["cpu10k"]/a["cpu10k"])}，P99 帧间隔 {change(b["p99"]/a["p99"])}。两档速率范围重叠。九路两次在控制前因动态预留不足停止，不能列为有效速度。</p></section>',
       '<section><h2>03　短任务的等待成本</h2>',
       '<p>每份任务仍单独启动原版游戏。让最多两个进程在标题界面部分重叠加载，依次核对资源后再进入，每个逻辑帧照常执行。</p>',
       table(['进程','含启停帧/秒','活跃总帧/秒','到齐中位秒','每万帧 CPU 秒','提交余量最低 GiB'],[
           row([x['width'],fmt(x['cold_hz']),fmt(x['active_hz']),f"{x['first_to_last_ready_s']:.2f}",f"{x['cpu10k']:.2f}",f"{x['commit_min']/1024:.2f}"])for x in early]),
       '<p class="note">这是额外 50 个原生客户端。重叠加载的八路中，仅首批完成，第二批启动受保护停止，故不进入推荐。选择器在距实测最高吞吐 3% 以内优先低 CPU 成本，其后看高分位延迟和内存。3% 是工程选择，没有统计置信含义。</p></section>',
       '<section><h2>04　单工作线程上的新候选</h2>',
       f'<p>只针对没有图像输出的进程，减少标准界面图片的末端显示网格计算。每 120 帧一块，两次重放使用互补开关。四对的边际更新吞吐观察范围为 {change(min(gain))} 至 {change(max(gain))}。</p>',
       table(['实验','配对位置','原始微秒/帧','候选微秒/帧','帧速变化','较快块数'],[
          row([('勇者'if z['scene']=='hero'else'树人')+' '+str(i+1),fmt(v['n']),f"{v['base_us']:.2f}",f"{v['on_us']:.2f}",change(v['rate_ratio']),f"{v['faster']} / {v['periods']}"])for i,(z,v)in enumerate(zip(dose['pairs'],bands))]),
       '<p class="note">比较两次重放中同一帧位置的工作量。两个条件都执行资格检查，和整个进程的净加速不同。块之间相关。该候选尚未通过完整游戏等价验证。</p></section>',
       '<section><h2>05　证据边界</h2>',
       '<p>本机 Windows、Ryzen 9 8945HX、约 31.2 GiB 物理内存。所有数值限定于声明的独立副本和操作区间。驱动仍有固定按键、时钟和回读开销。后台负载会带来波动。</p><p>单个工作场景的内存预约不适用于整局。自动控制、模型更新、获胜概率、其他游戏或带画面播放均需另测。绝对时钟、底层长按和双击等未完全一致的字段单独保留。</p>',
       '<details><summary>查看可复算数字来源</summary><ul>'+''.join('<li>'+k+' <code>'+v+'</code></li>'for k,v in sorted(sources.items()))+'</ul></details></section></main>',
       '<footer>SKULGYM　·　仅作工程研究　 /　固定输入实机快照</footer>']
    style=CSS
    content='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>小骨原版引擎 · 实机帧速与容量</title><style>'+style+'</style><body>'+''.join(body)+'</body></html>'
    return content,sources

CSS="""
*{box-sizing:border-box}body{margin:0;background:#f3f5f2;color:#1b3332;font:16px/1.75 "Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
header,main,footer{max-width:1070px;margin:auto;padding:24px 42px}header{padding-top:42px}
.top,figcaption{display:flex;justify-content:space-between;gap:1em;flex-wrap:wrap;font-weight:600;color:#216156}
.top,footer,small{font-size:13px}h1{font-weight:740;font-size:clamp(32px,5vw,54px);line-height:1.2;letter-spacing:-.05em;margin:28px 0 10px}
h2{font-size:24px;margin:0 0 16px}p{margin:12px 0}header p{color:#265f56}.dek{color:#314344;font-size:18px}
main{padding-top:0}aside{display:grid;grid-template-columns:repeat(3,1fr);background:#123c37;color:white;padding:25px 20px;border-radius:16px}
aside div{padding:0 18px;border-left:1px solid #44706c}aside div:first-child{border:0}aside strong{display:block;font-size:34px}aside small{color:#c0ded8}
section{padding:32px 0;border-bottom:1px solid #c5d1cb}section:last-child{border:0}
.scroll{overflow-x:auto;margin:20px 0}table{width:100%;border-collapse:collapse;font-size:14px;white-space:nowrap;background:white}
td,th{text-align:right;padding:10px 12px;border-bottom:1px solid #dae4dd}th{background:#e2ebe5;color:#22423d}
td:first-child,th:first-child{text-align:left;font-weight:650}.note{font-size:14px;color:#425950;border-left:3px solid #39806a;padding:0 15px}
.plots{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:22px 0}figure{margin:0;background:white;border-radius:14px;padding:18px}
figcaption{margin-bottom:8px}.bar{display:grid;grid-template-columns:40px 1fr 52px;gap:10px;font-size:13px;align-items:center;margin:7px 0}
.bar i{background:#e9eeec;height:13px;border-radius:2px;overflow:hidden}.bar b{display:block;height:100%}.bar strong{text-align:right}
details{padding:12px;background:#e9eeeb;overflow-wrap:anywhere}summary{cursor:pointer}code{display:block;font-size:11px}footer{padding-bottom:40px;color:#48615a}
@media(max-width:690px){header,main,footer{padding:20px}aside,.plots{grid-template-columns:1fr}aside div{border:0;padding:8px 12px}aside strong{font-size:26px}h2{font-size:21px}}
@media print{body{background:white;font-size:12px}main,header{padding:10px}section{page-break-inside:avoid;padding:15px 0}*{print-color-adjust:exact}details{display:none}}
"""
def publish(file):
    content,src=make()
    if file.exists()or file.with_suffix('.sources.json').exists():raise ValueError('new target only')
    file.write_text(content,encoding='utf8',newline='\n')
    file.with_suffix('.sources.json').write_text(json.dumps(dict(code=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
          output=hashlib.sha256(file.read_bytes()).hexdigest(),data=src),sort_keys=True,indent=1),encoding='utf8')
    print('WROTE',len(src),'tables',content.count('<table>'))
if __name__=='__main__':publish(Path(sys.argv[1]))
