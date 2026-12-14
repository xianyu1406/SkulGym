// Traverse every measured and simulated frame using a canvas test double.
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const assert=require("node:assert/strict");
const dir=process.argv[2] || path.resolve(__dirname,"../../reports-v5.1.1/results");
const contents=fs.readFileSync(path.resolve(dir,"replay.html"),"utf8");
const js=contents.split("<script>")[1].split("</script>")[0];
let draws=0;
const elements={},ctx={};
for(const k of ["beginPath","arc","stroke","fill","fillText","strokeRect","fillRect","clearRect","lineTo","moveTo","setTransform"]){
  ctx[k]=(...args)=>{
    for(const arg of args) if(typeof arg==="number")assert(Number.isFinite(arg));
    if(k==="clearRect")draws++;
  };
}
function el(){return {children:[],value:"",dataset:{},style:{},classList:{toggle(){}},getContext:()=>ctx,
    append(...items){this.children.push(...items)},replaceChildren(){this.children=[]}}}
const sandbox={assert,document:{getElementById:k=>elements[k]??=el(),createElement:el},window:{addEventListener(){}}};
vm.runInNewContext(js+'\n'+`
assert.equal(selected.id,18);assert($("siblings").children.length>0);
assert.equal(at,selected.focus);
assert.equal(data.length, +__COUNT__);
for(const r of data){
 $("sample").value=r.i;
 load();
 assert.equal(selected.i,r.i);
 for(let i=0;i<=r.end;i++) seek(i);
 assert.equal(at,r.end);
}
for(const b of $("examples").children)b.onclick();
$("group").value="pressure";$("arm").value="active";$("type").value="";filter();
assert.equal($("sample").children.length,36);
$("type").value="active";filter();
assert($("sample").children.length>0);
$("prev").onclick();$("next").onclick();
`.replace("__COUNT__",process.argv[3]||"816"),sandbox);
console.log(draws,"draw calls, timeline controls and filters verified");
