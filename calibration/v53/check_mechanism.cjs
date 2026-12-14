// Offline canvas/DOM contract test. No external dependencies or game.
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const html=fs.readFileSync(process.argv[2]||'reports-v5.3/coast-replay.html','utf8');
const script=html.split('<script>')[1].split('</script>')[0];
let frames=0;
class Node{
 constructor(){this.value='';this.children=[]}
 getContext(){return context}
 append(v){this.children.push(v)}
 replaceChildren(...v){this.children=v}
}
const context={}, nodes={};
for (const k of ['beginPath','stroke','fill','fillText','fillRect','clearRect','arc','setLineDash','moveTo','lineTo','strokeRect','closePath','rect','save','restore','clip']){
 context[k]=(...args)=>{for(const a of args)if(typeof a==='number')assert(Number.isFinite(a)); if(k==='clearRect')frames++}
}
const api={assert,expected:+(process.argv[3]||0),document:{createElement(){return new Node()},getElementById(id){return nodes[id]??=new Node()}},Option:class{constructor(label,value){this.value=value}}};
vm.runInNewContext(script+`
assert.equal(data.length,48)
for(let i=0;i<data.length;i++){
 $('pick').value=i;load();assert.equal(index,i)
 for(let j=0;j<=max;j++)draw(j)
 $('risk').onclick();$('prev').onclick();$('next').onclick()
}`,api)
console.log(frames,'paired playhead and control checks')

