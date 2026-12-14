// No browser account or client is needed. Test compressed packets and canvas controls.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const file=fs.readFileSync(process.argv[2]||'reports-v5.4/results/replay.html','utf8');
const script=file.split('<script>')[1].split('</script>')[0];
let count=0;
class Node {
 constructor(){this.value='';this.children=[]}
 getContext(){return ctx}
 append(v){this.children.push(v)}
 replaceChildren(...v){this.children=v}
}
let ctx={},nodes={};
for(let k of ['fillText','fillRect','clearRect','beginPath','lineTo','moveTo','arc','fill','stroke','save','restore','rect','clip','setLineDash','strokeRect']){
 ctx[k]=(...args)=>{for(let v of args)if(typeof v==='number')assert(Number.isFinite(v));if(k==='clearRect')count++}
}
const sandbox={Blob,atob,Response,DecompressionStream,Uint8Array,assert,expected:+(process.argv[3]||0),Option:class{constructor(label,value){this.value=value}},document:{getElementById(id){return nodes[id]??=new Node()},createElement(){return new Node()}}};
(async()=>{
 await vm.runInNewContext(script.slice(0,script.lastIndexOf('filter();'))+`
 (async()=>{
 assert.equal(traces.length,catalog.length)
 if(expected)assert.equal(catalog.length,expected)
 for(let i=0;i<catalog.length;i++){
   $('trial').value=i;await load();assert.equal(entry.id,catalog[i].id);
   for(let k=1;k<=entry.n;k++)seek(k);
   for(let b of $('events').children)b.onclick()
   $('prev').onclick();$('next').onclick()
 }
 for(let b of $('quick').children)await b.onclick()
 for(let k of ['high','archer','defer','failure','clear','budget']){
  $('phase').value=$('mode').value='';$('type').value=k;
  await filter()
  assert.equal($('trial').children.length,catalog.filter(t=>t.tags.includes(k)).length)
 }
 })()`,sandbox)
 console.log(count,'render passes, all episodes and filters verified')
})().catch(e=>{console.error(String(e).slice(0,500));process.exitCode=1})
