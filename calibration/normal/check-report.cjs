// Local HTML integration tests. Launch a separate, disposable, headless
// test profile only. Browser connections are limited to local project files.
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict')
const {pathToFileURL}=require('node:url')
const root=path.resolve(__dirname,'../..'),reports=path.join(root,'reports-normal')
const {chromium}=require(path.resolve(root,'../../work/chapter1/report-test/node_modules/playwright-core'))
const test=async()=>{
 const browser=await chromium.launch({executablePath:path.join(process.env.ProgramFiles,'Google/Chrome/Application/chrome.exe'),headless:true,args:['--disable-gpu','--disable-background-networking','--disable-extensions','--no-first-run']})
 const out=path.join(reports,'screens',process.argv[2]);fs.mkdirSync(out,{recursive:true})
 try{
  const ctx=await browser.newContext({viewport:{width:1480,height:1000},offline:true,locale:'zh-CN'})
  const p=await ctx.newPage();const errs=[]
  p.on('pageerror',e=>errs.push(e.message));p.on('console',m=>{if(m.type()==='error')errs.push(m.text())})
  const file=name=>{const f=path.resolve(reports,name);assert(f.startsWith(reports+path.sep));assert(fs.existsSync(f));return pathToFileURL(f).href}
  p.setDefaultTimeout(12000)
  if(process.argv[3]!=='-'){
   await p.goto(file(process.argv[3]))
   await p.locator('#registry button').first().waitFor()
   console.log(await p.title(),await p.locator('#title').textContent(),await p.locator('#registry button').count())
   await p.screenshot({path:path.join(out,'progress.png')})
   await p.locator('#sample').selectOption('formal')
   await p.locator('#sample').selectOption('new')
   await p.locator('#sample').selectOption('old')
   await p.locator('#sample').selectOption('all')
   await p.locator('#registry button').last().click()
   const links=await p.locator('a').evaluateAll(els=>els.map(e=>e.getAttribute('href')))
   for(const a of links){if(a.startsWith('#'))continue;const f=path.resolve(reports,a.split('#')[0]);assert(fs.existsSync(f),f)}
   await p.setViewportSize({width:412,height:790})
   await p.evaluate(()=>scrollTo(0,0));await p.screenshot({path:path.join(out,'compact.png')})
   const spread=await p.evaluate(()=>document.body.scrollWidth-document.documentElement.clientWidth);assert(spread<=2,spread)
   await p.setViewportSize({width:1480,height:1000})
  }
  if(process.argv[4]){
   await p.goto(file(process.argv[4])+'#tick=678')
   const v=p.locator('video')
   await p.waitForFunction(()=>{const v=document.querySelector('video');return v.readyState>=2&&!v.seeking&&v.currentTime>10})
   console.log('movie',await v.evaluate(q=>[q.videoWidth,q.videoHeight,q.duration,q.currentTime]))
   await p.screenshot({path:path.join(out,'screen-rec.png')})
   await p.locator('#next').click()
   await p.waitForFunction(()=>!document.querySelector('video').seeking)
   assert((await p.locator('#clock').textContent()).includes('679'))
   await p.locator('#begin').click()
   assert((await v.evaluate(q=>q.currentTime))<.05)
  }
  assert.deepEqual(errs,[]);console.log('PASS')
 }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})
