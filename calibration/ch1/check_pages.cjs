// Optional browser checks for our own generated HTML only. Run with an isolated
// browser profile and HTTP disabled. No real browser session, game, or profile.
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const out=path.resolve(process.argv[2]);
const player=path.resolve(process.argv[3]);
const report=path.resolve(process.argv[4]);
const target=process.env.SKUL_BROWSER;
assert(target && fs.existsSync(target));
fs.mkdirSync(out,{recursive:false});
async function inspect(){
  const browser=await chromium.launch({executablePath:target,headless:true,chromiumSandbox:true,
    args:['--disable-gpu','--disable-background-networking','--disable-extensions','--no-first-run','--disable-sync']});
  const errors=[];
  try {
    const ctx=await browser.newContext({viewport:{width:1390,height:960},deviceScaleFactor:1,offline:true});
    await ctx.route(/^https?:\/\//,r=>r.abort());
    const page=await ctx.newPage();
    page.on('pageerror',e=>errors.push(e.message));
    page.setDefaultTimeout(20000);
    await page.goto(pathToFileURL(player).href);
    await page.waitForFunction(()=>document.getElementById('jump').max>100);
    const ticks=Number(await page.locator('#jump').getAttribute('max'));
    const rows=await page.locator('#run option').count();
    assert(rows>0);
    const mark=Math.floor(ticks*.79);
    await page.locator('#jump').fill(String(mark));
    await page.locator('#step').click();
    assert.equal(Number(await page.locator('#jump').inputValue()),mark+1);
    await page.locator('#back').click();
    assert.equal(Number(await page.locator('#jump').inputValue()),mark);
    await page.locator('#speed').selectOption('4');
    await page.locator('#play').click();
    await page.waitForFunction(a=>Number(document.querySelector('#jump').value)>a,mark+4);
    await page.locator('#play').click();
    assert.equal((await page.locator('#warning').innerText()).trim(),"");
    await page.screenshot({path:path.join(out,'replay.png')});
    await page.locator('#jump').fill(String(ticks));
    const stage=await page.locator('#stage').innerText();
    await page.screenshot({path:path.join(out,'end.png')});
    if(path.basename(player)==="best.html"){
      assert.equal(ticks,31821);
      assert.match(stage,/Chapter2/);
    }
    if(await page.locator('#mark').count()){
      const keys=page.locator('#mark option');
      assert((await keys.count())>=2);
      await page.locator('#mark').selectOption({index:1});
      const chosen=await page.locator('#mark').inputValue();
      assert.equal(await page.locator('#jump').inputValue(),chosen);
      if(path.basename(player)==="chronicle.html"){
        await page.goto(pathToFileURL(player).href+'#run=0&tick=27492');
        await page.reload();
        await page.waitForFunction(()=>document.getElementById('jump').value==='27492');
        assert.match(await page.locator('#stage').innerText(),/Chapter1/);
        assert.match(await page.locator('#summary').innerText(),/首领计数/);
      }
    }
    const all=await page.locator('#kind option').count();
    assert(all>=5);
    await page.locator('#kind').selectOption({index:1});
    await page.locator('#events button').first().click();
    assert.equal((await page.locator('#warning').innerText()).trim(),"");
    await page.goto(pathToFileURL(report).href);
    console.log(JSON.stringify({player,ticks,rows,stage,eventTypes:all}));
    for(const [width,height] of [[1390,960],[414,915]]){
      await page.setViewportSize({width,height});
      const info=await page.evaluate(()=>({
        title:document.title,
        sections:document.querySelectorAll('article').length,
        headers:document.querySelectorAll('thead').length,
        invalid:[...document.querySelectorAll('a[href^="#"]')].filter(a=>!document.getElementById(a.getAttribute('href').slice(1))).map(x=>x.innerText),
        overflow:document.documentElement.scrollWidth-window.innerWidth,
        userHeadline:document.querySelector('h1').innerText
      }));
      console.log(JSON.stringify({width,...info}));
      await page.screenshot({path:path.join(out,'report-'+width+'.png')});
      assert(info.headers>=10 && info.sections>=6 && !info.invalid.length);
      assert(info.overflow<3,"report wider than viewport");
    }
    assert.deepEqual(errors,[]);
    console.log("PASS local browser");
  } finally { await browser.close() }
}
inspect().catch(e=>{console.error(e.message);process.exitCode=1});
