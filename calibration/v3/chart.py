"""Self-contained chart and local frame inspector built only from scored rows."""

import csv
import gzip
import json

from data import OUT, read

NAMES = {
    35: ("地面命中", 41, "判定与扣血同帧，伤害数值有差异"),
    32: ("地面落空", 25, "双方都有判定，没有对敌扣血"),
    62: ("自然受击", 144, "箭矢同帧命中，后续近战漏判"),
    72: ("冲刺回避", 136, "第 13 帧接触箭矢，双方均未扣血"),
}
FIELDS = (
    "x",
    "sim_x",
    "y",
    "sim_y",
    "hp",
    "sim_hp",
    "damage",
    "sim_damage",
    "key",
    "action",
    "clip",
    "mode",
    "cd1",
    "sim_cd1",
    "cd2",
    "sim_cd2",
    "pressed",
    "released",
    "evasion",
    "safe",
    "game",
    "unity",
    "actorDt",
)


def render(out):
    samples = {}
    labels = {}
    for r in read(out / "events.json"):
        if r["split"] != "blind" or r["profile"] == "targets":
            continue
        k = int(r["file"].split("/")[1][:3])
        labels[k] = r
        samples[k] = {
            "name": r["file"].split("/")[1].split(".")[0],
            "type": r["profile"],
            "frames": [],
            "events": r["labels"],
            "first": r["first"],
        }
    with gzip.open(out / "frames.csv.gz", "rt", encoding="utf8") as fp:
        for r in csv.DictReader(fp):
            if r["split"] != "blind" or r["profile"] == "targets":
                continue
            k = int(r["file"].split("/")[1][:3])
            samples[k]["frames"].append(
                [r[x] if x in ("action", "clip") else round(float(r[x]), 6) for x in FIELDS]
            )
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1390" height="920" viewBox="0 0 1390 920" font-family="Microsoft YaHei,sans-serif">'
    ]

    def rect(x, y, w, h, col, rad=0):
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{col}" rx="{rad}"/>')

    def txt(x, y, t, size=16, col="#192d39", weight=400, align="start"):
        svg.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{col}" text-anchor="{align}">{t}</text>'
        )

    def line(x, y, r, b, col="#d7e0df", w=1):
        svg.append(f'<line x1="{x}" x2="{r}" y1="{y}" y2="{b}" stroke="{col}" stroke-width="{w}"/>')

    bg = "#EFF4F3"
    dark = "#102d39"
    mute = "#536B78"
    green = "#008576"
    blue = "#3D56C4"
    red = "#B44430"
    rect(0, 0, 1390, 920, bg)
    txt(51, 45, "SKULGYM    /    V3     •     BLIND TEST", 16, green, 700)
    txt(50, 96, "初始角色战斗事件对照", 38, dark, 700)
    txt(50, 133, "同一输入，独立推进。时间轴从左到右按 60 Hz 物理帧计，虚线标出选中帧。", 18, mute)
    for idx, (k, (title, frame, caption)) in enumerate(NAMES.items()):
        r = samples[k]
        rows = r["frames"]
        f = rows[frame]
        top = 170 + idx * 172
        rect(42, top, 1306, 158, "white", 16)
        txt(68, top + 40, f"{k:03}   {title}", 22, dark, 700)
        txt(68, top + 79, caption, 15, mute)
        txt(68, top + 122, f"第 {frame} 帧", 17, dark, 700)
        start = max(0, frame - 21)
        end = min(len(rows) - 1, frame + 17)

        def xx(value, lo=start, hi=end):
            return 460 + (value - lo) * 590 / (hi - lo)

        for j in range(start, end + 1):
            x = xx(j)
            if j % 5 == 0:
                line(x, top + 26, x, top + 121)
                txt(x, top + 143, j, 13, mute, 400, "middle")
        svg.append(
            f'<path d="M {xx(frame)} {top + 15} v 111" stroke="#BC5A25" stroke-dasharray="3 4" stroke-width="2"/>'
        )
        for z, (side, label, col) in enumerate([("real", "真机", green), ("sim", "V3", blue)]):
            y = top + 50 + z * 55
            txt(394, y + 6, label, 17, col, 700)
            line(460, y, 1050, y, "#C9D5D9", 2)
            for key, legend in [
                ("start", "起手"),
                ("cast", "判定"),
                ("hit", "命中"),
                ("hurt", "扣血"),
                ("evade", "回避"),
            ]:
                for j, _ in r["events"][side].get(key, []):
                    if not start <= j <= end:
                        continue
                    if key == "cast" and [x for x in r["events"][side].get("hit", []) if x[0] == j]:
                        continue
                    textcol = red if key == "hurt" else col
                    rect(xx(j) - 24, y - 15, 48, 30, textcol, 6)
                    txt(xx(j), y + 5, legend, 14, "white", 700, "middle")
            txt(1091, y + 5, f"HP   {int(f[4 + z])}", 16, col, 700)
            txt(1206, y + 5, f"输出   {int(f[6 + z])}", 16, col, 700)
    txt(
        50,
        892,
        "示例来自冻结后自主片段。完整 76 条记录可在 compare.html 中选择、暂停、逐帧查看。",
        16,
        mute,
    )
    svg.append("</svg>")
    (out / "examples.svg").write_text("".join(svg), encoding="utf8")
    html = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SkulGym V3 · 盲测回放</title><style>
*{box-sizing:border-box}body{margin:auto;max-width:1180px;padding:30px;background:#eff4f3;color:#122d39;font:16px/1.5 "Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums} h1{font-size:30px;margin:4px 0 15px}small{color:#008576;font-weight:bold;letter-spacing:.1em}
nav,main,footer{background:white;border-radius:14px;padding:18px;margin:16px 0}nav,footer{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
button,select{border-radius:8px;padding:10px 15px;background:#153848;color:white;font:inherit;border:none;cursor:pointer}button:hover,button:focus{background:#00786b} select{min-width:230px;flex:1}input{flex:1;accent-color:#008576;min-width:145px}
svg{display:block;width:100%}table{width:100%;text-align:right;border-collapse:collapse}td,th{padding:9px;border-bottom:1px solid #dbe6e5}td:first-child,th:first-child{text-align:left} .r{color:#008576}.s{color:#3D56C4}
#meta,#ev,#input{margin:12px 0}#meta{color:#526a74}#ev{font-weight:600}a{color:#008576}
@media(max-width:800px){body{padding:12px}main{overflow-x:auto}table{min-width:730px}}</style>
<small>SKULGYM · V3 / 76 BLIND TRIALS</small><h1>真机与仿真逐帧对照</h1>
<nav><select id="trial"></select><button onclick="pick(35,41)">命中</button><button onclick="pick(32,25)">落空</button><button onclick="pick(62,144)">受击</button><button onclick="pick(72,136)">回避</button><button onclick="pick(65,130)">误差案例</button></nav>
<main><div id="meta"></div><svg viewBox="0 0 1060 346" id="chart"></svg>
<footer><button onclick="advance(-1)">−1</button><button id="play">播放</button><button onclick="advance(1)">+1</button><input id="frame" type="range" min="0"><b id="time"></b></footer>
<div id="input"></div><div id="ev"></div><table><thead><tr><th>来源</th><th>X</th><th>Y</th><th>生命</th><th>累计输出</th><th>投掷 CD</th><th>回收 CD</th><th>动作</th></tr></thead><tbody id="vals"></tbody></table></main>
<p>绿色为真机，蓝色虚线为独立模拟。横纵位置以起点为零，冷却显示剩余比例。部分角色同时有多个事件，表内动作是该帧的持续状态。按左右键单帧查看。<a href="VALIDATION.md">验收明细</a></p>
<script>
const db=__DB__, by=id=>document.getElementById(id),sel=by("trial"),slider=by("frame"),modes=["空闲","AttackA","AttackB","JumpAttack","SkullThrowing","Rebone"],cn={start:"启动",cast:"判定",fire:"发射",touch:"接触",hit:"命中",contact:"来袭",hurt:"扣血",evade:"闪避",end:"结束",interrupted:"取消"}
let active=null, timer=0
for(const row of Object.values(db))sel.add(new Option(row.name+' · '+row.type,Number(row.name.slice(0,3))))
function stop(){clearInterval(timer);timer=0;by("play").textContent="播放"}
function pick(key,idx){stop();sel.value=key;active=db[key];slider.max=active.frames.length-1;slider.value=Math.min(idx,+slider.max);draw()}
function advance(n){stop();slider.value=Number(slider.value)+n;draw()}
function draw(){
 const data=active.frames,i=Number(slider.value),r=data[i],n=data.length-1,x=j=>100+940*j/n
 by("meta").textContent=active.name+"　"+(active.first?"首个状态分歧在第 "+active.first.tick+" 帧，字段 "+active.first.fields.join("、"):"全段未触发状态分歧阈值")+"　·　未提供逐帧敌人位置"
 by("time").textContent=i+' / '+n+' 帧'
 let h=""
 for(let [idx,k,label] of [[0,0,"水平位移"],[1,2,"垂直位移"],[2,4,"生命"],[3,6,"累计输出"]]){
 const hi=Math.max(...data.flatMap(a=>[a[k],a[k+1]])),lo=Math.min(...data.flatMap(a=>[a[k],a[k+1]])),y=v=>idx*83+71-(v-lo)*57/Math.max(hi-lo,0.001)
 h+='<text x="0" y="'+(idx*83+39)+'" fill="#385766">'+label+'</text>'
 for(let z=0;z<2;z++) h+='<polyline stroke="'+(z?"#3D56C4":"#008576")+'" fill="none" stroke-width="'+(z?2:4)+'" stroke-dasharray="'+(z?"5 3":"none")+'" points="'+data.map((a,j)=>x(j)+","+y(a[k+z])).join(" ")+'"/>'
 }
 h+='<line x1="'+x(i)+'" x2="'+x(i)+'" y1="0" y2="330" stroke="#BA5A32" stroke-width="2"/>'
 by("chart").innerHTML=h
 by("input").textContent='动作码 '+r[8]+'　按下 / 释放位掩码 '+r[16]+' / '+r[17]+'　游戏帧 '+r[20]+'　Unity 帧 '+r[21]+'　角色 dt '+r[22]
 by("ev").textContent=["real","sim"].map((side,j)=>{let es=Object.entries(active.events[side]).filter(([k,v])=>cn[k]&&v.some(a=>a[0]===i)).map(([k])=>cn[k]);return (j?"V3　":"真机　")+(es.join(" · ")||"—")}).join("　　　 ")
 by("vals").innerHTML=[0,1].map(z=>'<tr class="'+(z?"s":"r")+'"><td>'+(z?"V3":"真机")+'</td>'+[0,2,4,6,12,14].map(k=>'<td>'+r[k+z].toFixed(k===4||k===6?0:4)+'</td>').join("")+'<td>'+(z?modes[r[11]]:(r[10]||r[9]||"未报告"))+'</td></tr>').join("")
}
sel.onchange=()=>pick(+sel.value,0);slider.oninput=()=>{stop();draw()}
by("play").onclick=()=>{if(timer){stop();return}if(slider.value===slider.max)slider.value=0;by("play").textContent="暂停";timer=setInterval(()=>{slider.stepUp();draw();if(slider.value===slider.max)stop()},66)}
document.onkeydown=e=>{if(e.key==="ArrowLeft"||e.key==="ArrowRight"){e.preventDefault();advance(e.key==="ArrowLeft"?-1:1)}}
pick(35,41)
</script></html>"""
    (out / "compare.html").write_text(
        html.replace("__DB__", json.dumps(samples, separators=(",", ":")).replace("</", "<\\/")),
        encoding="utf8",
    )


if __name__ == "__main__":
    render(OUT / "final")
