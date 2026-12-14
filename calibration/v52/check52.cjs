// Exercise the bundled data and controls against a DOM/canvas test double.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const input=fs.readFileSync(process.argv[2]||'reports-v5.2/results/replay.html','utf8');
const js=input.split('<script>')[1].split('</script>')[0];
let draws=0;
const nodes={},ctx={};
for(const k of ['fillRect','fillText','beginPath','arc','clearRect','stroke']){
 ctx[k]=(...x)=>{for(const a of x)if(typeof a==='number')assert(Number.isFinite(a));if(k==='clearRect')draws++}
}
class Node {
 constructor(){this.value='';this.children=[]}
 getContext(){return ctx}
 append(x){this.children.push(x)}
 replaceChildren(...xs){this.children=xs}
}
let world={assert,expected:+(process.argv[3]||318),document:{getElementById(id){return nodes[id]??=new Node()},createElement(){return new Node()}},
 Option:class{constructor(label,value){this.label=label;this.value=value}}};
vm.runInNewContext(js+`
assert.equal(data.length,expected)
for(let k=0;k<data.length;k++){
 $('sample').value=k;load();assert.equal(chosen.id,data[k].id)
 for(let j=0;j<=+$('time').max;j++)seek(j)
 for(const btn of $('events').children)btn.onclick()
 $('next').onclick();$('prev').onclick()
}
for(const tag of ['strict','loss','all_cast','third_contact','four_plus','invalid']){
 $('tag').value=tag;filter()
 assert.equal($('sample').children.length,data.filter(t=>t.tags.includes(tag)).length)
}`,world);
console.log(draws,'drawing passes and filters verified')
