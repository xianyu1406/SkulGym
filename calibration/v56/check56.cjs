// No browser account or game. Validate decompression, frame arithmetic and event controls.
const vm=require('node:vm'), assert=require('node:assert/strict'),fs=require('node:fs');
const html=fs.readFileSync(process.argv[2],'utf8');
const js=html.split('<script>')[1].split('</script>')[0];
let nodes={},calls=0,ctx={};
class Box {
 constructor(){this.children=[];this.value=''}
 getContext(){return ctx}
 append(...xs){this.children.push(...xs)}
 replaceChildren(...xs){this.children=xs}
}
for(let m of ['fillText','fillRect','clearRect','beginPath','lineTo','moveTo','stroke','setLineDash'])ctx[m]=(...args)=>{
 for(let a of args)if(typeof a==='number')assert(Number.isFinite(a))
 if(m==='clearRect')calls++
};
const opts={document:{getElementById:id=>nodes[id]??=new Box(),createElement:()=>new Box()},Option:class{constructor(name,v){this.value=v}},Blob,Uint8Array,atob,DecompressionStream,Response,performance,requestAnimationFrame:()=>{},assert,expected:Number(process.argv[3]||0)};
const tests=[
 "(async()=>{",
 "assert.equal(packets.length,list.length);if(expected)assert.equal(list.length,expected);",
 "for(let i=0;i<list.length;i++){",
 "$('trial').value=i;await load();assert.equal(active.data.length,entry.n+1);",
 "for(let j=0;j<=entry.n;j++){seek(j);assert.equal(frame,j)}",
 "for(let btn of $('events').children)btn.onclick();",
 "$('step').onclick();$('back').onclick();$('go').onclick();$('go').onclick();",
 "assert(!playing);",
 "}",
 "for(let tag of ['risk','redirect','repeat','ledger','pass','failure','wave','two','equip','gold','safety','route','stuck']){",
 "$('kind').value=tag;await filter();assert.equal($('trial').children.length,list.filter(x=>x.tags.includes(tag)).length)",
 "}",
 "})()"
].join('\n');
vm.runInNewContext(js.slice(0,js.lastIndexOf('filter();'))+tests,opts)
 .then(()=>console.log('Checked all episodes, frames, filters and events.',calls,'paints'))
 .catch(e=>{console.error(String(e).slice(0,800));process.exitCode=1})
