const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const html=fs.readFileSync('预测与规划.html','utf8');
const boxes={};
for (let m of html.matchAll(/\bid="(\w+)"/g))boxes[m[1]]={value:'',textContent:'',innerHTML:'',setAttribute(k,v){this[k]=v}};
boxes.policy.textContent=html.match(/id="policy" type="application\/json">([\s\S]*?)<\/script>/)[1];
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1],ctx=vm.createContext({document:{getElementById:id=>boxes[id]}});
vm.runInContext(script,ctx);
function rat(s){let[a,b]=s.split('/');return Number(a)/Number(b||1)}
function check(x,y){assert(Math.abs(x-y)<1e-10,String([x,y]))}
assert(boxes.scores.innerHTML.includes('25.5%')&&boxes.scores.innerHTML.includes('57.75%'));
let rows=0;
for(let tie of [0,1]){
 const data=fs.readFileSync(tie?'allocation_last_tie.csv':'allocation_first_tie.csv','utf8').trim().split(/\r?\n/).slice(1);
 for(let line of data){
  const [p,q,e,f,h,x,label,untreated,gap,source,raw,early,late,a,b,best,delta]=line.split(',').map(rat);
  const r=ctx.calculate(p,q,e,f,h,tie);
  for(const [value,truth]of [[r.x,x],[r.brier,label],[r.unprotected,untreated],[r.a,a],[r.b,b],[r.best,best],[r.late,late],[r.early,early],[r.observed,source],[r.raw,raw],[r.a-r.b,delta]])check(value,truth);
  rows++;
 }
}
assert.equal(rows,3750);boxes.resource.onclick();assert(!boxes.phase2.hidden);
assert(boxes.next.innerHTML.includes('64%')&&boxes.next.innerHTML.includes('50%')&&boxes.reason.textContent.includes('不重叠'));
const plans=JSON.parse(boxes.policy.textContent);assert.equal(Object.keys(plans).length,384);
let both=0,forced=0;
for(const [key,v]of Object.entries(plans)){
 const [limit,coins,owned,help,passed]=key.split('-').map(Number);
 boxes.steps.value=String(limit);boxes.money.value=String(coins);boxes.item1.checked=(owned&1)>0;boxes.item2.checked=(owned&2)>0;
 boxes.help.checked=Boolean(help);boxes.passed.checked=Boolean(passed);boxes.passed.onchange();
 assert(!/NaN|undefined|Infinity/.test(boxes.next.innerHTML+boxes.alternatives.innerHTML+boxes.reason.textContent));
 if(!passed&&v.collect.success>0&&v.pass.success>0){both++;if(boxes.reason.textContent.includes('不重叠'))forced++}
 for(const g of [v.pass,v.collect])if(g.action)check(g.values[g.action],g.success)
}
assert.equal(both,130);assert.equal(forced,8);
boxes.risk.onclick();boxes.reset.onclick();assert(!boxes.phase1.hidden);
console.log('PASS 3750 treatment and tie calculations, 768 goal queries, 8 strictly distinct decisions');
