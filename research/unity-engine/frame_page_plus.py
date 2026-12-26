"""Add a chronological extension without rewriting the previous eight-lane report."""
from pathlib import Path
import json,hashlib,sys
import frame_page
from frame_page import must,HOME,table,row,fmt,change
from native_capacity_export import reconstruct
from paired_completion import calculate

def generate():
    base,sums=frame_page.make()
    def data(name):
        p=HOME/name;sums[name]=hashlib.sha256(p.read_bytes()).hexdigest()
        return json.loads(p.read_bytes())
    cohort=data('native-width-upper26.json')
    stats=reconstruct(cohort['batches']);must(stats==cohort['stats']and set(stats)==set(('7','8','9')),'joint window')
    raw=data('censored-work26.json')
    z=calculate(raw['blocks']);must(z==raw['expected'],'exposure')
    fields=z['effects'];six=[stats[k]for k in ('7','8','9')]
    widths=table(['并发','同时活跃','合计帧/秒','含启停帧/秒','单活跃进程帧/秒','每万帧 CPU 秒','合计峰值 GiB'],[
       row([r['width'],f"{100*r['all_active']:.1f}%",fmt(r['active_hz']),fmt(r['cold_hz']),fmt(r['per_active_client']),f"{r['cpu10k']:.2f}",f"{r['group_private']/1024:.2f}"])for r in six])
    baseline='九路两次在控制前因动态预留不足停止，不能列为有效速度。'
    must(base.count(baseline)==1,'scope')
    base=base.replace(baseline,'另有两次九路启动未取得余量就停止。系统空闲增多后，九路出现完整测量，见下表。')
    extension='<h3>七、八、九路的后续复测</h3><p>使用同一套按阶段核验内存的协调程序，按 7、8、9、9、8、7 顺序进行。每档两批，均保留初始化成本。下列 48 个进程与前一组分开计时。</p>'+widths
    extension+='<p class="note">九路是真正同时运行的九个游戏客户端。只在实测余量充足的窗口通过，使用的是同一份 6,000 帧短战，不能外推为整局容量。基于较早资料的 13 组合选择器仍不包含九路。</p>'
    anchor='</section><section><h2>03'
    must(base.count(anchor)==1,'layout')
    base=base.replace(anchor,extension+anchor)
    q4='</section><section><h2>05';must(base.count(q4)==1,'cost evidence')
    extra='<h3>普通与魔镜 0 至 10 的固定输入复核</h3>'
    extra+=f'<p>{z["attempts"]} 次启动共完成 {fmt(z["frames"])} 帧。每个条件四次相同开局，闭环玩家策略关闭。七个完全可比的入口全部是首领战。</p>'
    extra+=table(['同量观察','入口数','活跃吞吐变化','含启停变化','CPU 成本变化'],[
       row(['完整操作带',f"{z['all_match']} / {z['cases']}",change(fields['rate']),change(fields['inclusive']),change(fields['cpu'])]),
       row(['至少 120 帧的共同前缀',f"{z['shared']} / {z['cases']}",change(fields['shared']),'不适用','不适用'])])
    extra+=f'<p class="note">交叉条件的分歧比例比原路径自身高 {z["reference_excess"]*100:.2f} 个百分点。相对两组内部平均值高 {z["pooled_excess"]*100:.2f} 个百分点。不能排除额外偏差，尚未将省去网格的实验推入默认训练。</p>'
    base=base.replace(q4,extra+q4)
    anchor='</ul></details>'
    extra=''.join('<li>'+f+' <code>'+sums[f]+'</code></li>'for f in ('native-width-upper26.json','censored-work26.json'))
    base=base.replace(anchor,extra+anchor)
    base=base.replace('最多同时加载 2 个标题','最多 2 个客户端同时初始化').replace('标题等待','标题界面等待')
    base=base.replace('原始设置','初始设置').replace('持续任务的候选','持续运行的优先配置').replace('频繁重启的候选','频繁重启的优先配置')
    base=base.replace('下列 48 个进程与前一组分开计时。','下列 48 个进程与前一组分开计时。九路相对七路，活跃帧率低 0.29%，每万帧 CPU 时间高 25.56%，优先七路。')
    base=base.replace('九路是真正同时运行的九个游戏客户端。','九路通过时全体同时活跃的时间约占 89%。')
    base=base.replace('</style>','header,main,footer,.scroll{min-width:0;width:100%}h3{margin-top:23px}table{font-variant-numeric:tabular-nums}@media(max-width:690px){.scroll:before{content:"左右滑动查看其余列";font-size:11px;color:#43645b}td:first-child,th:first-child{position:sticky;left:0;background:#eef4f0}}'+'</style>')
    return base,sums
def publish(file):
    active,sums=generate()
    must(not file.exists()and not file.with_suffix('.sources.json').exists(),'new page')
    file.write_text(active,encoding='utf8',newline='\n')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    meta=dict(sources=sums,prior=sha(Path(frame_page.__file__)),builder=sha(Path(__file__)),output=sha(file))
    file.with_suffix('.sources.json').write_text(json.dumps(meta,indent=1,sort_keys=True),encoding='utf8')
    print('CHECKS',len(sums),active.count('<table>'),meta['output'])
if __name__=='__main__':publish(Path(sys.argv[1]))
