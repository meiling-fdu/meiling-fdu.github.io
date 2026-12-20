// Optional local browser regressions. Requires Playwright, Chrome and _tools/preview.py.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const posts = require('../assets/data/csdn-posts.json').filter(p => p.available);
const base = 'http://localhost:8037/';
const week = 168 * 3600 * 1000;

async function cycle(page) {
  // Make all posts regular in this browser only, regardless of the current week.
  await page.route('**/csdn-posts.json', route => route.fulfill({
    json: posts.map(p => ({ ...p, published: null }))
  }));
  await page.goto(base);
  const seen = [];
  for (const [width, count] of [[1440, 17], [375, 23], [390, 13], [1110, posts.length - 53]]) {
    await page.setViewportSize({ width, height: 844 });
    if (width === 390) await page.reload();
    await page.waitForSelector('#blog-star a[href]');
    await page.waitForFunction(w => !!document.querySelector('#sky a') === (w >= 1110), width);
    assert.equal(await page.locator('.recent').count(), 0);
    const batch = await page.evaluate(async n => {
      const ids = [];
      const cancel = event => event.preventDefault();
      document.addEventListener('click', cancel);
      const stars = document.querySelectorAll('.spark');
      for (let i = 0; i < n; i++) {
        const a = stars[i % stars.length];
        ids.push(a.dataset.id);
        a.click();
        await new Promise(resolve => setTimeout(resolve, 1));
      }
      document.removeEventListener('click', cancel);
      return ids;
    }, count);
    seen.push(...batch);
  }
  assert.deepEqual(seen.sort(), posts.map(p => p.id).sort());
  console.log('Random cycle passed across mobile, reload and desktop', seen.length);
}

async function expiry(page) {
  const now = Date.parse('2026-12-20T12:00:00Z');
  const fixture = posts.slice(0, 4).map((p, i) => ({
    ...p, published: [new Date(now - week + 1000).toISOString(),
      '2026-12-13T20:00:00+08:00', null, new Date(now - 2 * week).toISOString()][i]
  }));
  await page.clock.install({ time: now - 60000 });
  await page.clock.pauseAt(now);
  await page.route('**/csdn-posts.json', route => route.fulfill({ json: fixture }));
  await page.goto(base);
  await page.waitForSelector('#blog-star a[href]');
  const recent = page.locator('.recent');
  const regular = () => page.locator('.spark:not(.recent)').evaluateAll(links =>
    [...new Set(links.map(a => a.dataset.id))].sort());
  assert.equal(await recent.count(), 1);
  assert.equal(await recent.getAttribute('href'), fixture[0].url);
  assert.deepEqual(await regular(), fixture.slice(1).map(p => p.id).sort());
  await page.clock.runFor(999);
  assert.equal(await recent.count(), 1);
  await page.clock.runFor(1);
  assert.equal(await recent.count(), 0);
  assert.deepEqual(await regular(), fixture.map(p => p.id).sort());
  console.log('Open page expired at 168 hours exactly. Offset and unknown dates passed.');
}

async function gold(page) {
  await page.goto(base + 'gold/');
  await page.waitForSelector('.recent');
  const stars = page.locator('.recent');
  const targets = await stars.evaluateAll(links => links.map(a => a.href));
  assert.deepEqual([...targets].sort(), posts.slice(-5).map(p => p.url).sort());
  for (const [i, url] of targets.entries()) {
    const [popup] = await Promise.all([page.waitForEvent('popup'), stars.nth(i).click()]);
    assert.equal(popup.url(), url);
    assert.equal(await popup.evaluate(() => window.opener), null);
    await popup.close();
    assert.equal(await stars.nth(i).getAttribute('href'), url);
    const ordinary = await page.locator('.spark:not(.recent)').evaluateAll(as => as.map(a => a.href));
    assert(ordinary.every(href => !targets.includes(href)));
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForFunction(() => !document.querySelector('#sky a'));
  assert(!targets.includes(await page.locator('#blog-star a').getAttribute('href')));
  console.log('Five dedicated gold destinations and mobile reading history passed.');
}

(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    for (const test of [cycle, expiry, gold]) {
      const context = await browser.newContext({ viewport: { width: 1440, height: 960 } });
      const errors = [];
      context.on('weberror', e => errors.push(e.error().message));
      context.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
      // Stop every external request locally, including new tabs.
      await context.route('**/*', route => route.request().url().startsWith(base)
        ? route.continue() : route.fulfill({ contentType: 'text/html', body: 'Test destination' }));
      const page = await context.newPage();
      page.setDefaultTimeout(6000);
      await test(page);
      assert.deepEqual(errors, []);
      await context.close();
    }
  } finally {
    await browser.close();
  }
})();
