// DOM smoke check for the offline file, separate from decoded video verification.
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path")
const src=fs.readFileSync(process.argv[2],"utf8")
const script=src.split("<script>")[1].split("</script>")[0]
const ids=new Set([...src.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]))
const dom={}
class Element{
 constructor(tag){this.tagName=tag;this.currentTime=0;this.value="";this.children=[];this.paused=true;this.clientWidth=640;this.classList={add(){},remove(){}}}
 append(...parts){this.children.push(...parts)}
 replaceChildren(...children){this.children=children}
 getContext(t){assert.equal(t,"2d");return pen}
 pause(){this.paused=true}
 play(){this.paused=false}
}
const pen={stroke(){},setLineDash(){},beginPath(){},drawImage(){},lineTo(x,y){assert(Number.isFinite(x)&&Number.isFinite(y))},fillRect(x,y,w,h){assert([x,y,w,h].every(Number.isFinite))}}
const document={createElement:t=>new Element(t),getElementById:id=>{assert(ids.has(id));return dom[id]??=new Element("DIV")},addEventListener(){}}
const options={document,assert,URLSearchParams,location:{hash:"#tick=30"},Option:class{constructor(a,b){this.text=a;this.value=b}},requestAnimationFrame(){},
 file:filename=>fs.existsSync(path.join(path.dirname(process.argv[2]),filename)),result:val=>console.log(val)}
vm.runInNewContext(script+`
assert.equal(v.src,r.video);assert(file(v.src));assert.equal($("source").href,r.video)
v.onloadedmetadata()
assert.equal(at,30)
$("previous").onclick();assert.equal(at,29)
$("next").onclick();assert.equal(at,30)
$("begin").onclick();assert.equal(at,1)
go(r.ticks+200);assert.equal(at,r.ticks)
$("speed").onchange({target:{value:2}});assert.equal(v.playbackRate,2)
for(const q of ["重要节点","首领","受伤","恢复","购物与拾取","所有房间"]){
 $("scope").value=q;events()
 assert.equal($("list").children.length,menu.length)
 for(const e of menu){e.el.onclick();assert.equal(at,Math.max(1,e[0]))}
}
assert.equal(menu.length,r.rooms.length+1)
for(const evt of r.hp){go(evt[0]);assert.equal(at,Math.max(1,evt[0]))}
result({file:r.video,frames:r.ticks,rooms:r.rooms.length,hp:r.hp.length,events:r.events.length,failures:0})
`,options)
