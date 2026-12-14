const path=require("node:path"),fs=require("node:fs"),assert=require("node:assert/strict")
const {pathToFileURL}=require("node:url")
const root=path.resolve(__dirname,"../.."), folder=path.join(root,"reports-normal/reviews",process.argv[2])
const {chromium}=require(path.resolve(root,"../../work/chapter1/report-test/node_modules/playwright-core"))
async function check() {
 const b=await chromium.launch({executablePath:path.join(process.env.ProgramFiles,"Google/Chrome/Application/chrome.exe"),headless:true,args:["--disable-gpu","--disable-background-networking","--disable-extensions","--no-first-run"]})
 try{
 const p=await b.newPage({offline:true,locale:"zh-CN",viewport:{width:1460,height:900}})
 const issues=[]
 p.on("pageerror",e=>issues.push(e.message))
 p.on("request",r=>{if(!r.url().startsWith("file:"))issues.push(r.url())})
 const data=JSON.parse(fs.readFileSync(path.join(folder,"journeys.json"),"utf8"))
 await p.goto(pathToFileURL(path.join(folder,"index.html")).href)
 assert.deepEqual(issues,[])
 const checkWidth=async()=>assert.ok(await p.evaluate(()=>document.body.scrollWidth<=window.innerWidth+2))
 await checkWidth()
 for(const q of data.runs){
    await p.selectOption("#run",q.key)
    assert.equal(await p.locator("#curve polyline").count(),q.rooms.length?2:0)
    assert.equal(await p.inputValue("#range"),String(Math.max(0,q.rooms.length-1)))
    if(q.rooms.length){
      assert((await p.textContent("#sha")).includes(q.sha))
      await p.locator('#stages button').first().click()
      assert.equal(await p.inputValue("#range"),"0")
    }
    assert(!/NaN|undefined/.test(await p.locator("body").innerText()))
 }
 await p.setViewportSize({width:384,height:750})
 await checkWidth()
 for(const [group,rows]of [["fresh",data.runs.filter(d=>d.original)],["old",data.runs.filter(d=>!d.original)],["check",data.runs.filter(d=>d.issues.length)],["any",data.runs]]){
   await p.selectOption("#group",group)
   assert.equal(await p.locator("#run option").count(),rows.length)
   await checkWidth()
 }
 await p.locator("#rows button").first().click()
 assert.equal(await p.inputValue("#run"),data.runs[0].key)
 assert.deepEqual(issues,[])
 console.log("PASS",data.runs.length,"trials; all controls, hash links, filters, responsive, no network")
 }finally{await b.close()}
}
check().catch(e=>{console.error(e);process.exitCode=1})
