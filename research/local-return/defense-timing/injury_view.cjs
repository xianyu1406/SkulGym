'use strict';
// No interaction with a live browser. Independently check model, scope and budget changes.
const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm'),path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'防御指令和模型排名.html'),'utf8');
const expected=JSON.parse(fs.readFileSync(path.join(__dirname,'view_expected.json'),'utf8'));
const json=src.match(/id="data">([\s\S]*?)<\/script>/)[1],script=src.match(/<script>([\s\S]*?)<\/script>/)[1];
const nodes={};
for(const m of src.matchAll(/\sid="([a-zA-Z0-9_]+)"/g))nodes[m[1]]={innerHTML:'',textContent:'',value:'',checked:false};
Object.assign(nodes.comp,{value:'uniform'});nodes.metric.value='weighted_nll';nodes.rule.value='all';nodes.data.textContent=json;
const ctx=vm.createContext({document:{getElementById(k){assert(nodes[k],k);return nodes[k]}}});
vm.runInContext(script,ctx);
const check=(x,y)=>assert(Math.abs(x-y)<1e-11);
function validate(){
  for(const n of ['observed','range','graph','headline','ruleText','caption','comparison','number']){
    let s=nodes[n].textContent+nodes[n].innerHTML;
    assert(s.length&&!/NaN|undefined|Infinity|\[object Object\]/.test(s),n);
  }
  assert.equal((nodes.comparison.innerHTML.match(/<tr /g)||[]).length,8);
  return vm.runInContext('draw()',ctx);
}
let count=0;
for(const [key,data]of Object.entries(expected)){
 const [model,m,rule,flag]=key.split('.'),[base,n,cut,low,high]=data;
 nodes.comp.value=model;nodes.metric.value=m;nodes.rule.value=rule;nodes.once.checked=flag==='1';nodes.once.onchange();
 nodes.zero.onclick();let x=validate();check(x.lo,base);check(x.hi,base);assert.equal(x.k,0);
 nodes.full.onclick();x=validate();check(x.lo,low);check(x.hi,high);assert.equal(x.k,n);
 nodes.flip.onclick();x=validate();assert.equal(x.k,cut===null?n:cut);assert.equal(x.flag===0,cut!==null);
 if(cut!==null&&cut>0){nodes.budget.value=cut-1;nodes.budget.oninput();assert.notEqual(validate().flag,0)}
 if(n>4){nodes.budget.value=4;nodes.budget.oninput();assert.equal(validate().k,4)}
 count++;
}
assert.equal(count,96);
console.log('PASS',count,'control combinations, score bounds, sign crossings, chart state and budget changes');
