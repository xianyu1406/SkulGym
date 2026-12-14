// Only local report assets. No page images or video recording.
const path=require("node:path"), fs=require("node:fs"), assert=require("node:assert/strict")
const {pathToFileURL}=require("node:url")
const root=path.resolve(__dirname,"../.."), report=path.join(root,"reports-normal/reviews",process.argv[2])
const {chromium}=require(path.resolve(root,"../../work/chapter1/report-test/node_modules/playwright-core"))
async function check() {
 const b=await chromium.launch({executablePath:path.join(process.env.ProgramFiles,"Google/Chrome/Application/chrome.exe"),headless:true,args:["--disable-gpu","--disable-background-networking","--disable-extensions","--no-first-run"]})
 try {
 const p=await b.newPage({offline:true,locale:"zh-CN",viewport:{width:1460,height:900}})
 const issues=[]
 p.on("pageerror",e=>issues.push(e.message));p.on("request",r=>{if(!r.url().startsWith("file:"))issues.push(r.url())})
 await p.goto(pathToFileURL(path.join(report,"index.html")).href)
 const data=JSON.parse(fs.readFileSync(path.join(report,"actors.json"),"utf8"))
 assert.equal(await p.locator("#trial option").count(),data.length)
 for(const [idx,rec] of data.entries()){
   await p.selectOption("#trial",String(idx))
   assert.equal(await p.locator("polyline").count(),rec.foes.length)
   assert.equal(await p.locator("#actors tr").count(),rec.foes.length)
   assert.equal(await p.textContent("#hash"),rec.hash)
   const ticks=await p.locator("#jumps button").count()
   if(ticks){await p.locator("#jumps button").first().click(); assert((await p.locator("#stamp").innerText()).includes("帧"))}
   await p.focus("#scrub");await p.keyboard.press("Home");assert.equal(await p.inputValue("#scrub"),"0")
   await p.keyboard.press("End")
   assert(!/NaN|undefined/.test(await p.locator("body").innerText()))
 }
 await p.setViewportSize({width:385,height:780})
 assert(await p.evaluate(()=>document.body.scrollWidth<=window.innerWidth+2))
 assert.deepEqual(issues,[])
 console.log("PASS",data.length,"encounters, local only, graph, timeline, mobile")
 } finally {await b.close()}
}
check().catch(e=>{console.error(e);process.exitCode=1})
