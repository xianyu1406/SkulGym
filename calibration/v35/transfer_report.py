"""Offline HTML time scrubber and calibration tables, generated from checked sessions."""

from plots import LABELS, render
from seal import DATA, read


def median(row, key):
    x = row[key]
    return "—" if x in ("None", "") else f"{float(x):g}"


def export(folder):
    groups = render(folder)
    data = read(folder / "summary.json")
    r = data["results"]
    lines = [
        "# 第一次迁移 · 分组验收",
        "",
        "同一张 05(Clone) 地图，9 个留出条件，每个条件每种策略 5 局。每种策略 45 局。严格按首次实际扣血判定，所有失败留在分母。验证门槛为真机成功率至少 80%，模拟与真机相差不超过 10 个百分点。",
        "",
        "| 策略 | 模拟成功 | 真机成功 | 真机减模拟 | 真机首次出招 | 成功局首次命中 | 真机空挥局 | 打错目标 | 超时 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for label, name in LABELS.items():
        a, b = r["sim"][label], r["live"][label]
        lines.append(
            f"| {name} | {a['success']}/{a['n']} ({a['rate']:.1%}) | {b['success']}/{b['n']} ({b['rate']:.1%}) | {(b['rate'] - a['rate']) * 100:+.2f} pp | {b['median_first_attack']} | {b['median_first_hit']:g} | {b['whiff_episodes']} | {b['wrong_target']} | {b['timeout']} |"
        )
    lines.extend(
        [
            "",
            "时刻均为从准备结束算起的物理帧中位数，首帧为 1。首次出招只统计实际启动过普攻的局，首次有效命中只统计命中局。空挥局指至少一次生效判定未扣任何目标的血。打错目标和空挥区分统计。未出现先受伤、同帧交换、主动退出或技术故障。pp 表示百分点。",
            "",
            "[逐局对照](episodes.html) · [全量分组 CSV](groups.csv) · [失败索引](failure-index.csv) · [每局文件与校验值](index.csv) · [冻结模型输出](ppo-logits.csv)",
            "",
        ]
    )
    for src, title in (("live", "真机在线闭环"), ("sim", "模拟器独立测试")):
        lines.extend(
            [
                f"## {title}",
                "",
                "| 准备条件 | 初始相对 x | 策略 | 成功 | 首次按下 | 首次出招 | 首次命中 | 空挥局率 | 空挥次数 / 判定 | 先受击率 |",
                "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        subset = [g for g in groups if g["source"] == src]
        for i in range(9):
            for g in subset:
                if int(g["case"]) != i:
                    continue
                dx = f"{float(g['dx']):.3f}"
                if g["dx_max"] != g["dx"]:
                    dx += f" 至 {float(g['dx_max']):.3f}"
                lines.append(
                    f"| {g['name']} | {dx} | {LABELS[g['policy']]} | {g['success']}/{g['n']} | {median(g, 'median_first_press')} | {median(g, 'median_first_attack')} | {median(g, 'median_first_hit')} | {float(g['whiff_rate']):.0%} | {g['whiff_casts']} / {g['casts']} | {float(g['hurt_rate']):.0%} |"
                )
        lines.append("")
    lines.extend(
        [
            "## 证据边界",
            "",
            "同一准备条件的重复试验用于检查稳定性。初始条件只有 9 组，5 次重跑不是 5 个独立关卡。模拟器的确定性策略同一起点会复现同一行为。结果不说明跨图泛化，也不证明 PPO 比距离规则更强。",
            "",
            "首次命中的时间由稳定角色 ID、地面 AttackA 或 AttackB 的生命结算前后差和玩家同时受击事件复核。另一个目标同时扣血但主目标已命中仍算成功，只有另一个目标扣血则失败。不使用累计伤害代替目标归属。",
            "",
        ]
    )
    (folder / "TABLES.md").write_text("\n".join(lines), encoding="utf8")
    inspector(folder)


def inspector(folder):
    import json

    comparisons = read(folder / "comparison.json")
    events = comparisons["records"]
    names = {
        "success": "命中",
        "timeout": "超时",
        "wrong_target": "错误目标",
        "hurt_first": "先受击",
        "trade": "交换",
        "running": "尚未终止",
        "technical": "技术故障",
        "abort": "中止",
    }
    model = []
    for r in events:
        model.append(
            dict(
                i=r["id"],
                p=LABELS[r["policy"]],
                c=r["case"],
                real=names[r["live"]],
                sim=names[r["sim"]],
                target=r["target_id"],
                dx=r["dx"],
                simdx=r["sim_history"][0]["obs"][0] * 4,
                events=r["frames"],
                history=r["live_history"],
                first=r["first_event"],
                dist=r["first_target"],
                forced=names[r["forced_end"]],
                file=r["source"],
            )
        )
    html = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SkulAgent 01 · 180 局真机记录</title>
<style>body{max-width:1140px;margin:auto;padding:28px 2%;color:#172f41;background:#eff4f6;font:16px/1.6 "Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
small{color:#007a70;font-weight:700;letter-spacing:.12em}h1{font-size:30px;margin:12px 0 6px}nav,main,section{background:white;padding:20px;border-radius:16px;margin:18px 0}nav,footer{display:flex;gap:10px;flex-wrap:wrap;align-items:center}footer{margin:14px 0}
button,select{background:#143b49;color:white;border:none;padding:9px 13px;border-radius:9px;font:inherit;cursor:pointer}button:hover{background:#007a70}select,input{flex:1;min-width:180px}input{accent-color:#007a70}
#e,#info,#diff{padding:10px 0}svg{width:100%;display:block}#bar{display:flex;flex-wrap:wrap;gap:8px}#bar b{font-size:14px;text-align:center;background:#f1f4f7;border-radius:7px;padding:9px;min-width:120px;flex:1}#bar .solid{color:white;background:#007a70}
a{color:#007a70}span{color:#4352ad}.sub{color:#51667B;font-size:14px}#a{color:#007a70;font-weight:bold}#d{color:#4352AD;font-weight:bold}</style>
<small>SKULAGENT 01　 /　 ONLINE TRANSFER</small><h1>180 局真机记录与离线差分</h1>
<div class="sub">选择一局，查看实际决策、目标距离和首次结算。横轴为计分帧，0 为准备结束。</div>
<nav><select id="sel"></select><button id="far">PPO 远距</button><button id="near">PPO 近距</button><button id="fail">固定按键失败</button><button id="f">下一处分歧</button></nav>
<main><div id="info"></div><div id="a"></div><div id="d"></div><svg id="chart" viewBox="0 0 1080 320"></svg>
<footer><button onclick="step(-1)">−1</button><button id="play">播放</button><button onclick="step(1)">+1</button><input type="range" id="pos" min="0"><b id="age"></b></footer><div id="e"></div><div class="sub" id="diff"></div></main>
<section><b id="decision"></b><p id="state"></p><div id="bar"></div><p class="sub">PPO 显示六个原始动作分数。规则和固定时序显示单热编码，随机策略六项等权。按左右键逐帧查看。</p><a id="raw">原始压缩真机记录</a></section>
<p class="sub">两条曲线仅画到双方都有相同输入的最后一帧。离线复演不继续填充未观察到的操作，不参与线上成绩。上方单列的模拟独立结果来自冻结前的闭环测试。只比较起点锁定实例，目标横坐标相对玩家，正数在右。</p>
<script>
const db=__DATA__,acts=[0,1,2,9,10,11],labels=['静止','左','右','普攻','左＋普攻','右＋普攻'],by=k=>document.getElementById(k),sel=by('sel'),bar=by('pos')
let q,timer=0
for(const s of db) sel.add(new Option(String(s.i).padStart(3,'0')+'　'+s.p+'　'+s.c+'　'+s.real,s.i))
function stop(){clearInterval(timer);timer=0;by('play').textContent='播放'}
function pick(i){stop();q=db[i];sel.value=i;bar.max=q.events.length;bar.value=q.first||bar.max;draw()}
function step(delta){stop();bar.value=+bar.value+delta;draw()}
function draw(){
 const i=+bar.value,n=q.events.length,k=Math.max(0,Math.floor((i-1)/4)),h=q.history[k],a=h.obs
 const seq=[[0,0,q.dx,q.simdx,0,0],...q.events],r=seq[i],X=j=>87+955*j/n
 by('info').textContent='第 '+q.i+' 号　'+q.p+'　初距 '+q.dx.toFixed(4)+'　锁定实例 '+q.target+'　模拟独立测试 '+q.sim
 by('a').textContent='真机闭环　'+q.real+'　　当前相对 x　'+Number(r[2]).toFixed(5)
 by('d').textContent='真机输入离线复演　'+q.forced+'　　当前相对 x　'+Number(r[3]).toFixed(5)
 const hi=Math.max(...seq.flatMap(d=>[d[2],d[3]]),.1),lo=Math.min(...seq.flatMap(d=>[d[2],d[3]]),0),Y=v=>212-174*(v-lo)/(hi-lo)
 let g=''
 for(let j=0;j<=4;j++){let v=lo+(hi-lo)*j/4;g+='<line x1="85" x2="1042" y1="'+Y(v)+'" y2="'+Y(v)+'" stroke="#dfe7ec"/><text x="70" y="'+(Y(v)+4)+'" fill="#51667b" text-anchor="end">'+v.toFixed(2)+'</text>'}
 for(const z of [0,1])g+='<polyline fill="none" stroke="'+(z?'#4452ad':'#008378')+'" stroke-width="'+(z?2.5:5)+'" stroke-dasharray="'+(z?'6 4':'none')+'" points="'+seq.map(d=>X(d[0])+','+Y(d[2+z])).join(' ')+'"/>'
 for(let j=0;j<n;j+=4){const code=q.history[j/4].code,w=X(Math.min(n,j+4))-X(j);g+='<rect x="'+X(j)+'" y="240" width="'+(w-1)+'" height="31" fill="'+(code>=9?'#bf5a30':'#1b4a5c')+'"/><text x="'+(X(j)+w/2)+'" y="261" fill="white" text-anchor="middle">'+code+'</text><text x="'+X(j)+'" y="295" fill="#536a78" text-anchor="middle">'+j+'</text>'}
 g+='<line x1="'+X(i)+'" x2="'+X(i)+'" y1="17" y2="276" stroke="#142d3d" stroke-width="2"/><text x="16" y="261" fill="#244555">动作</text>'
 by('chart').innerHTML=g;by('age').textContent='帧 '+i+' / '+n
 by('e').textContent=i?'实际按键码 '+r[1]+'　真机 / 仿真判定 '+r[8]+' / '+r[9]+'　目标 HP '+r[12]+' / '+r[13]+'　玩家 HP '+r[14]+' / '+r[15]:'首个控制窗口之前'
 by('diff').textContent='目标坐标首次差异 '+(q.dist||'无')+'　事件首次差异 '+(q.first||'无')+'　坐标阈值 0.002'
 by('decision').textContent='第 '+(k+1)+' 次决策　'+labels[acts.indexOf(h.code)]
 by('state').textContent='决策前相对 x '+(4*a[0]).toFixed(4)+'　朝向 '+(a[6]>0?'右':'左')+'　水平速度 '+(a[5]?(5*a[4]).toFixed(3):'未采样')+'　目标可见 '+a[3]
 by('bar').innerHTML=h.scores.map((v,j)=>'<b class="'+(acts[j]===h.code?'solid':'')+'">'+labels[j]+'<br>'+v.toFixed(3)+'</b>').join('')
 by('raw').href='../'+q.file
}
sel.onchange=()=>pick(+sel.value);bar.oninput=()=>{stop();draw()}
by('far').onclick=()=>pick(db.find(x=>x.p==='SkulAgent'&&x.dx>4).i);by('near').onclick=()=>pick(0);by('fail').onclick=()=>pick(26)
by('f').onclick=()=>pick(db.find(x=>x.i>q.i&&x.real!==x.sim)?.i??5)
by('play').onclick=()=>{if(timer){stop();return}if(bar.value===bar.max)bar.value=0;by('play').textContent='暂停';timer=setInterval(()=>{bar.stepUp();draw();if(bar.value===bar.max)stop()},90)}
document.onkeydown=e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();step(e.key==='ArrowLeft'?-1:1)}}
by('far').onclick()
</script></html>"""
    (folder / "episodes.html").write_text(
        html.replace("__DATA__", json.dumps(model, ensure_ascii=False, separators=(",", ":"))),
        encoding="utf8",
    )


if __name__ == "__main__":
    export(DATA / "results")
