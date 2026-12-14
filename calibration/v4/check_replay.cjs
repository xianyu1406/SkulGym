// Exercise every exported frame using an in-memory canvas, without a game or network.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const body = fs.readFileSync(path.resolve(__dirname,"../../reports-v4/results/replay.html"),"utf8");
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
assert.equal(tapes.length,252);
assert.equal(current.i,27);
assert.equal(at,78);
for (const x of tapes){
  $("episode").value=x.i;
  load();
  assert.equal(current.i,x.i);
  for (let j=0;j<=current.end;j++)go(j);
  assert.equal(at,current.end);
}
for (const button of $("examples").children)button.onclick();
assert.equal(current.i,18);
$("policy").value="ppo";$("exam").value="fresh";filter();
assert.equal($("episode").children.length,12);
$("prev").onclick();$("next").onclick();
`,sandbox);
console.log(draws,"draws verified for 252 paired timelines");
