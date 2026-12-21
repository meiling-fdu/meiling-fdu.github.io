// Run against the loopback preview. No external destinations are allowed.
const assert = require('node:assert/strict');
const pw = require('playwright');
const url = new URL(process.env.PREVIEW_URL || 'http://localhost:8037/');
assert(['127.0.0.1', 'localhost'].includes(url.hostname));
const sizes = [1920,1512,1440,1280,1200,1110,1024,900,820,768,700,620,430,414,393,390,375,360,320]
  .map(w => [w, w === 320 ? 568 : w < 500 ? 844 : w < 1000 ? 1024 : 960]);
sizes.push([844,390], [568,320]);

async function run(engine) {
  const browser = engine === 'chrome' ? await pw.chromium.launch({channel:'chrome'}) : await pw[engine].launch();
  const errors = [];
  async function page(options = {}) {
    const p = await browser.newPage({viewport:{width:1440,height:960}, reducedMotion:'reduce', ...options});
    p.setDefaultTimeout(5000);
    p.on('pageerror', e => errors.push(e.message));
    await p.route('**/*', route => {
      const target = new URL(route.request().url());
      if (target.origin === url.origin && !target.pathname.endsWith('.pdf')) return route.continue();
      errors.push(target.href);
      return route.abort();
    });
    return p;
  }
  try {
    const p = await page();
    p.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
    await p.addInitScript(() => {
      window.registrations = 0;
      const add = EventTarget.prototype.addEventListener;
      EventTarget.prototype.addEventListener = function (...args) {
        window.registrations++;
        return add.apply(this, args);
      };
    });
    const requests=[];
    p.on('request', r => requests.push(r.url()));
    await p.goto(url.href);
    await p.waitForSelector('.map-stats.ready');
    const links = p.locator('.figure-link'), viewer = p.locator('#figure-viewer');
    const figure = viewer.locator('img');
    const button = name => viewer.locator('[data-action=' + name + ']');
    const press = key => p.keyboard.press(key);
    const entries = await p.locator('.publication-entry').evaluateAll(nodes => nodes.map(e => ({
      title:e.querySelector('.publication-title').textContent.trim(), thumb:e.querySelector('img').src,
      src:e.querySelector('.figure-link').href
    })));
    assert.equal(entries.length, 6);
    assert.equal(await links.count(), entries.length);
    const tick = () => p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
    async function check(i) {
      await p.waitForFunction(src => {
        const img = document.querySelector('.figure-stage img');
        return img?.src === src && img.naturalWidth;
      }, entries[i].src);
      const state = await viewer.evaluate(d => {
        const img = d.querySelector('img'), r = img.getBoundingClientRect();
        const stage = img.parentElement.getBoundingClientRect();
        return [img.src,d.querySelector('#figure-caption').textContent,d.querySelector('#figure-count').textContent,
          d.contains(document.activeElement), r.width <= Math.min(stage.width,img.naturalWidth)+1 &&
          r.height <= stage.height+1 && Math.abs(r.width/r.height-img.naturalWidth/img.naturalHeight)<.01,
          d.scrollWidth<=innerWidth+1 && d.scrollHeight<=innerHeight+1,
          [...d.querySelectorAll('button')].every(b=>b.offsetWidth>=44&&b.offsetHeight>=44)];
      });
      assert.deepEqual(state,[entries[i].src,entries[i].title,(i+1)+' / '+entries.length,true,true,true,true]);
    }
    await p.evaluate(async () => {
      await Promise.all([...document.images].map(img => {img.loading='eager';return img.decode();}));
    });
    assert(!requests.some(path=>path.includes('/full/')));
    assert(await links.evaluateAll(nodes=>nodes.every(a=>{
      const img=a.querySelector('img'), style=getComputedStyle(img);
      return img.naturalWidth && style.objectFit==='contain' && style.objectPosition==='50% 50%' &&
        Math.abs(a.offsetWidth/a.offsetHeight-1.6)<.02;
    })));
    requests.length=0;
    for (const [width,height] of sizes) {
      await p.setViewportSize({width,height});
      await tick();
      const link = links.first();
      await link.evaluate(a => a.scrollIntoView({block:'center'}));
      await link.focus();
      const before = await p.evaluate(()=>scrollY);
      await press('Enter');
      for (let i=0;i<entries.length;i++) {
        await check(i);
        if (width === sizes[0][0]) {
          assert.deepEqual([...new Set(requests)],entries.slice(0,i+1).map(e=>e.src));
        }
        await press('ArrowRight');
      }
      await check(0);
      await press('Escape');
      await tick();
      assert(await link.evaluate(a => a===document.activeElement));
      assert.equal(await p.evaluate(()=>scrollY),before);
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    await p.setViewportSize({width:1440,height:960});
    await tick();
    await p.locator('#star-motion').evaluate(b=>b.click());
    const history = await p.evaluate(()=>JSON.stringify(sessionStorage));
    for (let i=0;i<entries.length;i++) {
      const link=links.nth(i);
      await link.focus();
      await press('Space');
      await check(i);
      await button('close').click();
      assert(await link.evaluate(a=>a===document.activeElement));
    }
    await links.first().click();
    await press('+');
    await tick();
    assert(await viewer.locator('.figure-stage.zoomed').count());
    await button('prev').click(); await check(entries.length-1);
    await button('next').click(); await check(0);
    await press('ArrowLeft'); await check(entries.length-1);
    await press('ArrowRight');
    for (let i=0;i<14;i++) await press('Tab');
    await press('Shift+Tab');
    await p.evaluate(()=>document.querySelector('.site-nav a').focus());
    await check(0);
    assert(await p.evaluate(()=>getComputedStyle(document.querySelector('.figure-stage img')).animationName==='none'));
    await figure.click();
    await viewer.locator('#figure-caption').click();
    await check(0);
    const size = async()=> (await figure.boundingBox()).width;
    const fit=await size();
    await button('in').click();
    assert(await size()>fit);
    await button('out').click(); assert.equal(await size(),fit);
    await figure.dblclick(); assert(await size()>fit);
    const left=(await figure.boundingBox()).x;
    await p.mouse.move(700,400);await p.mouse.down();await p.mouse.move(810,415,{steps:5});await p.mouse.up();
    assert((await figure.boundingBox()).x>left+50);
    await button('fit').click();assert.equal(await size(),fit);
    await p.mouse.move(720,400);await p.mouse.wheel(0,-220);
    await p.waitForFunction(()=>document.querySelector('.figure-stage.zoomed'));
    await press('0');await press('+');assert(await size()>fit);
    await press('ArrowRight');await check(1);
    await viewer.evaluate(d=>{for(let i=0;i<43;i++)d.querySelector('[data-action=next]').click();});
    await check((1+43)%entries.length);
    await p.mouse.click(5,6);
    assert(!await viewer.isVisible());
    assert.equal(await p.evaluate(()=>JSON.stringify(sessionStorage)),history);
    assert(await p.evaluate(()=>document.body.classList.contains('stars-paused')));
    assert(requests.every(path=>entries.some(e=>e.src===path)));
    const counts=await p.evaluate(()=>{
      const a=document.querySelector('.figure-link'),close=document.querySelector('[data-action=close]');
      const before=window.registrations;
      for(let i=0;i<30;i++){a.click();close.click();}
      return [window.registrations-before, document.querySelectorAll('.figure-link img').length];
    });
    assert.deepEqual(counts,[0,entries.length]);
    const optional=await page();
    await optional.route('**/missing-detail.webp',r=>r.fulfill({status:404,body:''}));
    await optional.goto(url.href);
    const original=optional.locator('.figure-link').first();
    await original.evaluate(a=>{a.href='missing-detail.webp';});
    const failed=optional.waitForResponse(r=>r.url().endsWith('missing-detail.webp'));
    await original.click();
    await failed;
    await optional.waitForFunction(()=>document.querySelector('.figure-stage img')?.naturalWidth>0);
    assert.equal(await optional.locator('.figure-stage img').evaluate(i=>i.src),entries[0].thumb);
    await optional.keyboard.press('Escape');
    // Decode a previous selection late, after moving to the next figure.
    const slow=await page();
    let release;
    const blocked=new Promise(resolve=>{release=resolve;});
    await slow.route(entries[0].src,async r=>{await blocked;await r.continue();});
    await slow.goto(url.href);
    const firstRequest=slow.waitForRequest(entries[0].src);
    await slow.locator('.figure-link').first().click();
    await firstRequest;
    const delayed=slow.waitForResponse(entries[0].src);
    await slow.keyboard.press('ArrowRight');
    await slow.waitForFunction(src=>document.querySelector('.figure-stage img').src===src,entries[1].src);
    release();
    await (await delayed).finished();
    await slow.waitForTimeout(150);
    assert.equal(await slow.locator('.figure-stage img').evaluate(i=>i.src),entries[1].src);
    const fail=await page();
    await fail.route('**/hierasia-bench.webp',r=>r.fulfill({status:404,body:''}));
    await fail.goto(url.href);await fail.locator('.figure-link').first().click();
    await fail.getByText('Figure unavailable').waitFor();
    await fail.keyboard.press('ArrowRight');
    await fail.waitForFunction(()=>document.querySelector('.figure-stage img').naturalWidth>0);
    await fail.keyboard.press('Escape');
    const nojs=await page({javaScriptEnabled:false});
    await nojs.goto(url.href);await nojs.locator('.figure-link').first().click();
    await nojs.waitForURL(entries[0].src);
    if (engine !== 'firefox') {
      const mobile = await page({hasTouch:true,isMobile:true,viewport:{width:390,height:844}});
      await mobile.goto(url.href);
      await mobile.locator('.figure-link').first().tap();
      const img = mobile.locator('.figure-stage img');
      await mobile.waitForFunction(()=>document.querySelector('.figure-stage img')?.naturalWidth);
      await mobile.waitForTimeout(150);
      const initial = await img.boundingBox();
      if (engine === 'chrome') {
        const cdp = await mobile.context().newCDPSession(mobile);
        const touch = (type, ...xs) => cdp.send('Input.dispatchTouchEvent', {type,
          touchPoints:xs.map((x,i)=>({x,y:390,id:i+1}))});
        await touch('touchStart',145,245);
        await touch('touchMove',110,280);
        await touch('touchMove',75,315);
        await touch('touchEnd');
        const large = await img.boundingBox();
        assert(large.width>initial.width*1.8);
        await touch('touchStart',190);
        await touch('touchMove',250);
        await touch('touchMove',270);
        await touch('touchEnd');
        assert((await img.boundingBox()).x>large.x+40);
        assert.equal(await mobile.locator('#figure-count').innerText(),'1 / '+entries.length);
      }
      await mobile.locator('[data-action=in]').tap();
      await mobile.setViewportSize({width:844,height:390});
      await mobile.waitForFunction(()=>innerWidth>innerHeight&&!document.querySelector('.figure-stage.zoomed'));
      assert((await img.boundingBox()).height<390);
      await mobile.locator('[data-action=next]').tap();
      await mobile.locator('[data-action=close]').tap();
      assert(!await mobile.locator('dialog').isVisible());
    }
    assert.deepEqual(errors,[]);
    console.log(engine,browser.version(),sizes.length,'sizes,',entries.length,'figures, interaction, fallback and lifecycle checks passed');
  } finally { await browser.close(); }
}
run(process.argv[2] || 'chrome').catch(e=>{console.error(e);process.exitCode=1;});
