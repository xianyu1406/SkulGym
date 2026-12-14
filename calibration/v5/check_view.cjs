// Validate timeline and filter controls with an in-memory canvas. No browser needed.
const vm = require("node:vm");
const path = require("node:path");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const dir=process.argv[2] || path.resolve(__dirname,"../../reports-v5/results");
const js=fs.readFileSync(path.join(dir,"replay.html"),"utf8").split("<script>")[1].split("</script>")[0];
let calls=0;
const elements={},ctx={};
for(const k of ["beginPath","arc","stroke","fill","fillText","strokeRect","fillRect","clearRect","lineTo","moveTo","setTransform"]){
 ctx[k]=(...args)=>{
    for(const v of args) if(typeof v==="number")assert(Number.isFinite(v));
    if(k==="clearRect")calls++;
 };
}
function el(){return {children:[],value:"",style:{},dataset:{},classList:{toggle(){}},getContext:()=>ctx,
    append(...items){this.children.push(...items)},replaceChildren(){this.children=[]}}}
const sandbox={assert,window:{addEventListener(){}},document:{getElementById:k=>elements[k]??=el(),createElement:el}};
vm.runInNewContext(js+'\n'+`
assert.equal(selected.id,13);
assert.equal(t,96);
for(const r of records){
 $("ep").value=r.i;
 load();
 assert.equal(selected.i,r.i);
 for(let i=0;i<=r.end;i++)jump(i);
 assert.equal(t,r.end);
}
for(const button of $("cases").children)button.onclick();
$("split").value="final";$("policy").value="candidate";$("route").value="";filter();
assert.equal($("ep").children.length,64);
$("route").value="switch";filter();
assert.equal($("ep").children.length,40);
$("prev").onclick();$("next").onclick();
`,sandbox);
console.log(calls,"frame draws including filter and event controls passed");
