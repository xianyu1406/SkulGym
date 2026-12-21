// No user browser needed. Validate all state transitions against independent totals.
'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const src=fs.readFileSync(process.argv[2],'utf8');
const payload=src.match(/id="payload">([\s\S]*?)<\/script>/)[1],app=src.match(/<script>([\s\S]*?)<\/script>/)[1];
const data=JSON.parse(payload),nodes={};
for(const m of src.matchAll(/\sid="([a-zA-Z0-9_]+)"/g))nodes[m[1]]={textContent:'',innerHTML:'',children:[],value:''};
nodes.payload.textContent=payload;
const context=vm.createContext({document:{getElementById(id){assert(nodes[id]);return nodes[id]}}});
vm.runInContext(app,context);
function testClean(){
 for(const s of ['where','bars','grid','headline','readout','parts','sum','origin','detail'])assert(!/NaN|undefined|Infinity|\[object Object\]/.test(nodes[s].innerHTML+nodes[s].textContent));
}
const close=(a,b)=>{if(a===null||b===null)assert.equal(a,b);else assert(Math.abs(a-b)<1e-10)};
const read=f=>JSON.parse(fs.readFileSync(f,'utf8')).all.stages;
let num=0,verified=0;
assert.equal(nodes.suite.value,'original');assert(nodes.headline.textContent.includes('方向相反'));
assert(nodes.bars.innerHTML.includes('75.0%')&&nodes.bars.innerHTML.includes('72.9%')&&nodes.bars.innerHTML.includes('-5.3'));
for(const [ix,[key,p]]of Object.entries(data).entries()){
 const ref=read(process.argv[ix+3]);const arms=Object.keys(p.arms);
 for(const a of arms)for(const b of arms)if(a!==b)for(let k=1;k<6;k++){
  const res=context.sums(context.paired(p,a,b,'all','all',k)),rev=context.sums(context.paired(p,b,a,'all','all',k));num++;
  assert.equal(res.n,rev.n);assert.equal(res.total+rev.total,0);assert.equal(res.parts[3].l+res.parts[3].w,0);
  res.metrics.forEach((m,i)=>{assert.equal(m.l,rev.metrics[i].r);assert.equal(m.a,rev.metrics[i].b)});
  if(a===p.left&&b===p.right){
   assert.equal(res.n,ref.paired);
   if(res.n){
    const expected=ref.stages[String(k)];
    close(res.metrics[0].delta,expected.milestone.gap);close(res.metrics[1].delta,expected.milestone.separate_conditional);
    close(res.metrics[2].delta,expected.milestone.paired_conditional);assert.equal(res.total,expected.target.difference);
    assert.equal(res.parts[0].n,expected.milestone.reach_both);assert.equal(res.parts[3].n,expected.milestone.reach_neither);
    verified++;
   }
  }
 }
 nodes.suite.value=key;nodes.suite.onchange();
 for(const t of ['all','zero','partial','full'])for(const level of ['all',...Array.from({length:12},(_,i)=>String(i-1))]){
  const subset=context.paired(p,p.left,p.right,t,level,1);
  let count=0;for(const q of p.rows)if(p.left in q.results && p.right in q.results && (t==='all'||q.traits===t)&&(level==='all'||q.tier===+level))count++;
  assert.equal(count,subset.length);
  nodes.tier.value=level;nodes.traits.value=t;nodes.traits.onchange();testClean();
 }
 nodes.tier.value='all';nodes.traits.value='all';nodes.tier.onchange();
 for(let k=1;k<6;k++)for(let m=0;m<3;m++){
  nodes.steps.onclick({target:{closest(){return {dataset:{ch:k}}}}});
  nodes.bars.onclick({target:{closest(){return {dataset:{mode:m}}}}});
  testClean()
 }
 nodes.right.value=nodes.left.value;nodes.right.onchange();assert.notEqual(nodes.left.value,nodes.right.value)
}
nodes.reset.onclick();assert.equal(nodes.left.value,'full');assert.equal(nodes.right.value,'no-neural');
assert.equal((nodes.grid.innerHTML.match(/data-unit=/g)||[]).length,100);
console.log('PASS',num,'ordered pair and stage comparisons,',verified,'independent reference stages, filters and reset');
