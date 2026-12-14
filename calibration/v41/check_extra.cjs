// Exercise every exported frame using an in-memory canvas, without a game or network.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const body = fs.readFileSync(path.resolve(__dirname,"../../reports-v4.1/results/extra.html"),"utf8");
const js = body.split("<script>")[1].split("</script>")[0];
const elements = {};
let draws = 0;
const ctx = {};
for (const name of ["beginPath","moveTo","lineTo","arc","fill","stroke","fillText","fillRect","clearRect","setTransform"]){
  ctx[name]=(...args)=>{
    for (const arg of args) if(typeof arg==="number")assert(Number.isFinite(arg));
    if(name==="clearRect")draws++;
  };
}
function element(){
  return {value:"",dataset:{},children:[],getContext:()=>ctx,
    replaceChildren(){this.children=[]},append(...items){this.children.push(...items)},
    appendChild(x){this.children.push(x)},style:{},classList:{toggle(){}}};
}
const sandbox={location:{hash:""},window:{addEventListener(){}},document:{getElementById:id=>elements[id]??=element(),createElement:element},assert};
vm.runInNewContext(js+'\n'+`
assert.equal(tapes.length,148);
assert.equal(current.i,0);
assert.equal(at,current.focus);
for (const x of tapes){
  $("episode").value=x.i;
  load();
  assert.equal(current.i,x.i);
  for (let j=0;j<=current.end;j++)go(j);
  assert.equal(at,current.end);
}
for (const button of $("examples").children)button.onclick();
assert.equal(current.loss>0,true);
$("policy").value="extra";$("exam").value="new";filter();
assert.equal($("episode").children.length,32);
$("prev").onclick();$("next").onclick();
`,sandbox);
console.log(draws,"draws verified for 148 paired timelines");
