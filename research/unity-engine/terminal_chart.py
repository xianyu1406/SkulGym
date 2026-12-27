"""Offline interactive review. This file uses only the aggregated, checked record."""
from terminal_ledger import assess,sha
from pathlib import Path
import sys,json,re
TITLE='从确认键到原生存档'
def check(v,k):
    if not v:raise ValueError(k)
def payload(doc):
    check(doc['schema']=='native-terminal-chain/v1' and doc['rows'],'source')
    labels=set();origins=set();out=[]
    for r in doc['rows']:
        check(re.fullmatch('[a-z0-9_]{1,50}',r['label'])and r['label']not in labels,'record')
        check(assess(r)==r['classification']and r['ui']['count']>0 and r['controls']>=r['king_tick']>0,'classification')
        check(all(q['stage']in ('home','result_panel','before_track','between_scenes','credits','playable_after','controlled_after')for q in r['ui']['parts']),'phase')
        check(r['arm']in ('normal','natural','audit','mapped','observe','both','follow'),'condition')
        labels.add(r['label']);origins.add(r['checkpoint_input'])
        out.append({k:r[k]for k in ('label','controls','arm','classification','game','cost','health','basis',
                  'reference','king_tick','ui','device','wait','turn','meter')})
    check(len(origins)==1,'same save')
    return dict(rows=out)
def render(doc,digest):
    context=payload(doc)
    data=json.dumps(context,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<','\\u003c').replace('&','\\u0026')
    check(re.fullmatch('[a-f0-9]{64}',digest),'source code')
    css=Path(__file__).with_name('terminal.css').read_text('utf8')
    return PAGE.replace('@@STYLE@@',css).replace('@@DIGEST@@',digest).replace('@@DATA@@',data)
PAGE=r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>从确认键到原生存档 · 小骨实机研究</title><style>@@STYLE@@</style></head>
<body><header><div class="box"><div class="row"><span class="mark"><svg viewBox="0 0 34 24" aria-hidden="true"><path d="M1 19h8V6h9v13h8V6h7" fill="none" stroke="#63dfba" stroke-width="3"/></svg>小骨实机研究</span><span>魔镜 2 · 第六章战前存档 · 输入与结算</span></div>
<h1>从确认键到原生存档</h1><p>出现胜利画面后，游戏读到了 AI 的按键吗？从同一份战前存档出发，核对按键读数和重开后的进度。</p>
</div></header>
<main>
<section id="overview">
<div class="row"><h2>选择一次真实运行</h2><span id="badge"></span></div>
<p id="context"></p><div id="buttons" role="group" aria-label="运行选择"></div>
<div class="statline" id="summary"></div><p id="explain" aria-live="polite"></p>
</section>
<section id="timeline">
<div class="row"><h2>胜利画面之后</h2><span class="micro" id="range"></span></div>
<p>横轴为结算控制序号，起点是第一次界面控制。各段宽度按控制次数绘制，实际墙钟时间另列。</p>
<div class="legend" id="legend"></div>
<div class="track"><div id="strip" class="bar"></div><div id="hairline"></div></div>
<input type="range" min="0" max="1" value="0" id="cursor" aria-label="检查界面控制序号">
<div id="axis"></div>
<div class="controls"><button id="prev">上一阶段</button><button id="next">下一阶段</button><button id="press">定位首个按键差异</button><output id="readout"></output></div>
<p id="dynamic"></p><div id="spot" class="micro"></div>
</section>
<section>
<div class="row"><h2>输入与持久化结果</h2><span class="label" id="coverage"></span></div>
<p>选择表中任一记录可切换上方时间轴。按键列使用旧接口的实际查询次数，同一帧可能查询多次。</p>
<div class="tablewrap" tabindex="0" aria-label="核验比较表，可横向滚动"><table>
<thead><tr><th>实机记录</th><th>界面控制</th><th>查询任意键</th><th>仅虚拟设备有输入</th><th>合并后新增响应</th><th>重开验收</th><th>主线胜场差</th><th>进程秒</th></tr></thead>
<tbody id="comparison"></tbody></table></div>
<p>“—”表示未采集或未产生相应文件。次数为零表示已观察、未出现。进程秒为各次启动的主机监测区间之和。</p></section>
<div class="tiles"><section><h3>战斗与界面分开计量</h3><p id="battle"></p><p id="time"></p></section><section><h3>这条证据能说明什么</h3><p id="meaning"></p><p>同一个起点的重复用于核对输入路径。它们不能代表整局胜率、其他存档的成功率或全部难度的表现。</p></section></div>
<details><summary>检查口径、缺失值和来源</summary>
<p>按键必须在同一个 Unity 帧内完成全部绑定，且非零读数与实际请求一致。物理键仍沿用原读数。输入适配仅作用于隔离副本的结果界面。没有调用游戏中的胜利、获得装备或跳转函数。</p>
<p>进入新的镜头不会自动归类为恢复可操作状态。结算控制在每批回复时有间断。最后一次请求也可能没有下一帧观测，这些都保留为未知。阶段边界以已记录的界面与地图读数为准。</p>
<p>当前存档已经保留主线通关记录。国王结算要求当次新击败、存活、原版胜利界面、正常返回以及独立复读后的原生进度。更大的收集目标单独计算。</p>
<p class="code" id="source"></p><p class="code">数据摘要 SHA-256　@@DIGEST@@</p>
</details>
<footer>本地离线记录 · 不连接游戏，不读取个人存档，不发送数据。</footer>
</main>
<script id="source-data" type="application/json">@@DATA@@</script>
<script>
"use strict";
const el=id=>document.getElementById(id),rows=JSON.parse(el("source-data").textContent).rows;
const num=v=>v==null?"—":v.toLocaleString("zh-CN"),fmt=x=>Number(x).toFixed(2);
const legend={result_panel:["结算面板","#385681"],before_track:["剧情与过渡","#6889b1"],credits:["字幕滚动","#946332"],between_scenes:["载入","#a6b5bf"],controlled_after:["新地图由剧情控制","#74588d"],playable_after:["新地图可操作","#178370"],home:["返回城堡","#105449"]};
const role={observe:"控制权观测",both:"方向观测",normal:"按键结束字幕",natural:"字幕自然结束",audit:"原接口",mapped:"双接口"};
let selected=0,current=null;
function write(id,text){el(id).textContent=text}
function node(tag,text,cls){const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n}
function names(i){
 const arm=rows[i].arm,list=rows.filter(x=>x.arm===arm),index=list.indexOf(rows[i]);
 return role[arm]+(list.length===1?"":" "+(index+1));
}
function button(i){
 const b=node("button",names(i));b.type="button";b.dataset.index=i;b.addEventListener("click",()=>pick(i));b.setAttribute("aria-pressed","false");return b;
}
function stat(tag,value,sub,cls){
 const p=node("div");p.append(node("span",tag,"micro"),node("span",value,"big numeral "+(cls||"")),node("div",sub,"tiny"));return p
}
function seek(t){
 const u=current.ui;t=Math.max(0,Math.min(t,u.count-1));
 const i=u.parts.findIndex(q=>q.start<=t&&t<q.end),a=u.parts[i];
 el("cursor").value=t;el("hairline").style.left=(100*(t+.5)/u.count)+"%";
 el("prev").disabled=i===0;el("next").disabled=i===u.parts.length-1;
 el("prev").onclick=()=>seek(u.parts[i-1].start);el("next").onclick=()=>seek(u.parts[i+1].start);
 write("readout","第 "+num(t)+" 次观测 · "+legend[a.stage][0]);
 el("cursor").setAttribute("aria-valuetext",el("readout").textContent);
 const k=a.keys;
 write("dynamic","这一阶段从 "+num(a.start)+" 到 "+num(a.end-1)+"，共 "+num(a.end-a.start)+" 个控制。记录到确认 "+num(k["4096"]||0)+" 次，取消 "+num(k["8192"]||0)+" 次，空输入 "+num(k["0"]||0)+" 次。");
 const first=current.device?.first;
 let detail="累计引擎时间步长 "+fmt(a.dt)+" 秒。界面冻结时读数可以为零。";
 if(first&&first.tick===t)detail="此处旧设备读数为假，同帧虚拟设备已绑定"+(first.mask===4096?"确认键":first.mask===8192?"取消键":"按键 "+first.mask)+"。"+(current.arm==="mapped"?"两路合并后返回真。":"只读条件保留原值。");
 write("spot",detail);
}
function pick(i){
 selected=i;current=rows[i];
 const r=current,u=r.ui,v=r.device,c=r.classification,g=r.game;
 document.querySelectorAll("button[data-index]").forEach((b)=>b.setAttribute("aria-pressed",String(Number(b.dataset.index)===i)));
 document.querySelectorAll("#comparison tr").forEach((tr,j)=>tr.classList.toggle("selected",j===i));
 const passed=c.king_handoff;
 write("badge",passed?"已独立重开并确认国王进度":g.reopened?"重开后验收未通过":"未提交存档");
 el("badge").className=passed?"ok":"";
 write("context","同一原生起点 · "+rows.length+" 次独立运行 · 本次为"+names(i)+"。");
 el("summary").replaceChildren(
   stat("击败国王",num(r.king_tick),"主控制序号"),
   stat("胜利画面生命",num(r.health),"原版游戏现场"),
   stat("按键核对一致",num(u.matched),num(c.unverified_ui)+" 次无相邻反馈"),
   stat("重开后的国王进度",passed?"已保留":g.committed?"未保留":"待确认",g.committed?"已导出并在新进程读回":g.reopened?"重开后没有提交":"未生成新的存档",passed?"good":"warn")
 );
 let reason;
 if(v?.physical)reason="这里还读到了物理设备输入，不能把返回结果单独归因于虚拟设备。";
 else if(v?.device_only)reason="旧接口查询时有 "+num(v.device_only)+" 次只在虚拟设备读到了有效按键。"+(r.arm==="mapped"?"两套输入合并后新增 "+num(v.joined_response)+" 次有效响应。":"原接口保留物理设备的读数。");
 else if(v)reason="在实际记录的任意键查询中，没有看到仅虚拟设备为真的时刻。";
 else if(r.wait.advance)reason="原版任务继续等待了 "+num(r.wait.advance)+" 次，结束了 "+num(r.wait.finish)+" 次。本次没有直接记录旧键盘接口的返回值。";
 else if(u.parts.at(-1).stage==="credits")reason="到达观察上限时字幕还在滚动，无法据此判断后面的输入等待。";
 else reason="没有同时采集两套输入的直接读数。可以核对界面与角色控制权，不能判定哪一个接口收到了按键。";
 write("explain",reason);
 const bar=el("strip"),leg=el("legend");bar.replaceChildren();leg.replaceChildren();const seen=new Set();
 for(const a of u.parts){
   const d=node("div",null,"part");d.style.backgroundColor=legend[a.stage][1];d.style.width=(100*(a.end-a.start)/u.count)+"%";bar.append(d);
   if(!seen.has(a.stage)){const item=node("span"),dot=node("i");dot.style.backgroundColor=legend[a.stage][1];item.append(dot,legend[a.stage][0]);leg.append(item);seen.add(a.stage)}
 }
 write("range",num(u.parts.length)+" 段 · "+num(u.count)+" 次控制");
 el("axis").replaceChildren(...[0,.25,.5,.75,1].map(v=>node("span",num(Math.round(v*(u.count-1))))));
 el("cursor").max=u.count-1;
 el("press").disabled=!v?.first;
 el("press").onclick=()=>{if(v?.first)seek(v.first.tick)};
 seek(v?.first?.tick??u.parts.at(-1).start);
 write("battle","本段主控制 "+num(r.controls)+" 次，首次改向记录在 "+num(r.turn)+"。进入返回流程前实测 "+fmt(r.meter.active_seconds)+" 秒。游戏内计时器净变化 "+num(r.meter.game_seconds)+" 秒。");
 write("time","含初始读取、游戏与已执行的独立复读，监测进程合计 "+fmt(r.cost.elapsed)+" 秒，采样 CPU "+fmt(r.cost.cpu)+" 秒，最高单进程私有内存 "+num(Math.ceil(r.cost.peak))+" MiB。");
 const extra=c.count_change===0?"主线记录仍为 "+num(g.wins_before)+" 场，本次未重复累加。":"主线记录变化 "+num(c.count_change)+"。";
 write("meaning",passed?extra+(c.goal_met?"当前存档目标已全部核实。":"仍有其他存档目标尚未完成。"):g.reopened?"本次已正常回城并独立读回。原检查把会重置的当局标志作为持久记录，拒绝提交。保留当时结论，永久剧情需另行复查。":"本次只确认出现原版国王击败与结局事件。持久化进度缺少完整证据，不计通过。");
 write("source","运行 "+r.label+"　阶段核验摘要 "+r.reference+"　现场记录摘要 "+r.basis);
}
for(const [i,r] of rows.entries()){
 el("buttons").append(button(i));const v=r.device,c=r.classification;
 const tr=node("tr");const title=node("td");title.append(button(i));tr.append(title);
 for(const q of [r.ui.count,v?.calls,v?.device_only,v?.joined_response])tr.append(node("td",num(q)));
 tr.append(node("td",c.king_handoff?"通过":r.game.reopened?"重开未通过":"未导出",c.king_handoff?"good":"warn"),node("td",num(c.count_change)),node("td",fmt(r.cost.elapsed)));
 el("comparison").append(tr);
}
el("cursor").oninput=e=>seek(Number(e.currentTarget.value));
el("strip").onclick=e=>{const rect=e.currentTarget.getBoundingClientRect();seek(Math.floor((e.clientX-rect.x)/rect.width*current.ui.count))};
write("coverage",rows.filter(r=>r.game.committed).length+" 次已提交 · "+rows.filter(r=>!r.game.committed).length+" 次未提交");
let focus=rows.findIndex(r=>r.classification.king_handoff&&r.classification.isolated_input_supported);
if(focus<0)focus=rows.findIndex(r=>r.device?.first);
pick(Math.max(0,focus));
</script></body></html>"""
def main(files):
    inp,out=map(Path,files)
    result=render(json.loads(inp.read_bytes()),sha(inp))
    with out.open('x',encoding='utf8',newline='\n')as stream:stream.write(result)
    print(sha(out))
if __name__=='__main__':main(sys.argv[1:])
