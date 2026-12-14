'use strict';
// Headless functional test. Draw calls are numeric checks, not a browser pixel comparison.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const input = fs.readFileSync(process.argv[2], 'utf8');
let js = input.split('<script>')[1].split('</script>')[0];
const ids = new Set([...input.matchAll(/\bid="([^"]+)"/g)].map(m => m[1]));
const dom = {};
let paints=0;
class Element {
 constructor(tag) { this.tagName=tag; this.children=[]; this.value=''; this.textContent=''; this.className='';this.clientWidth=810 }
 getContext(kind) {assert.equal(kind,'2d');return pen}
 replaceChildren(...v){this.children=[...v]}
 append(...v){this.children.push(...v)}
}
const pen={};
for(const fn of ['clearRect','drawImage','fillText','fillRect','lineTo','moveTo','beginPath','stroke','arc','fill','strokeRect']){
 pen[fn]=(...argv)=>{
   if(fn==='clearRect')paints++;
   for(let j=0;j<argv.length;j++)if(j>0||!['drawImage','fillText'].includes(fn))assert(Number.isFinite(argv[j]),fn+' '+argv.join(','));
 };
}
const document = {getElementById(id){assert(ids.has(id),id);return dom[id]??=new Element('DIV')},createElement(name){return new Element(name)},addEventListener(){}};
const opts={document,assert,Option:class{constructor(label,value){this.label=label;this.value=value}},performance,Blob,Uint8Array,atob,DecompressionStream,Response,requestAnimationFrame(){},expected:Number(process.argv[3]||0),summaryOut:x=>console.log(x)};
const test=`(async()=>{
  if(expected)assert.equal(runs.length,expected);
  assert.equal(payloads.length,runs.length);
  let total=0;
  for(let i=0;i<runs.length;i++){
    $('run').value=i;await load();
    assert.equal(data.curve.length,meta.ticks+1);await seek(meta.ticks);
    assert.equal(atTick(meta.ticks)[0][2],meta.hp);
    assert.equal(atTick(meta.ticks)[4],meta.loss);
    for(let t=0;t<=meta.ticks;t++){
      if(t%meta.stride===0)await seek(t);const r=atTick(t);
      if(t>0){
        assert(r[2]>=0&&r[2]<data.decisions.length);
        assert(data.decisions[r[2]].t<t);
        assert(Number.isFinite(r[0][0])&&Number.isFinite(r[0][1]));
      }
      if(t%79===0||t===meta.ticks||r[9]){await seek(t);assert.equal(frame,t)}
      total++;
    }
    for(const e of marks){await e.el.onclick();assert.equal(frame,e.at)}
    for(const choice of $('kind').children){
      $('kind').value=choice.value;filter();
      assert.equal(marks.length,data.events.filter(q=>choice.value==='all'||choice.value===q[1]).length)
    }
    await seek(0);await $('step').onclick();assert.equal(frame,1);await $('back').onclick();assert.equal(frame,0);
    await $('chart').onclick({offsetX:405});assert.equal(frame,Math.round(meta.ticks/2));
    $('play').onclick();$('play').onclick();assert(!playing);
  }
  summaryOut({loaded:runs.length,rows:total});
})()`;
vm.runInNewContext(js.slice(0,js.lastIndexOf("$('run').onchange();"))+test, opts).then(()=>console.log('PASS paints',paints)).catch(e=>{console.error(String(e.stack||e).slice(-1400));process.exitCode=1});
