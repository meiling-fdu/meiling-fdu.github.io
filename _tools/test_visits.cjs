// Local browser tests. Optional screenshot directory as the first argument.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const base = 'http://localhost:8037/';
const shots = process.argv[2];
const widths = [1920, 1512, 1440, 1280, 1110, 1024, 768, 390, 375];
const script = fs.readFileSync(path.join(__dirname, '../assets/js/visits.js'), 'utf8');

async function layouts(page) {
  const counts = [1, 2, 12, 1248, 12345, 123456, 1234567, null];
  for (const count of counts) {
    await page.unroute('**/homepage-visits.json');
    if (count !== 1248 && count !== null) {
      await page.route('**/homepage-visits.json', route =>
        route.fulfill({ json: { count, start: '2025-03-01' } }));
    }
    const response = page.waitForResponse('**/homepage-visits.json');
    await page.goto(base + (count === null ? 'counter-off/' : ''));
    await (await response).finished();
    await page.waitForSelector('#blog-star a');
    if (count !== null) await page.waitForSelector('.visit-count');
    for (const width of widths) {
      const height = width < 400 ? 844 : 960;
      await page.setViewportSize({ width, height });
      await page.evaluate(() => window.scrollTo({ top: document.body.scrollHeight, behavior: 'instant' }));
      await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
      const info = await page.evaluate(() => {
        const rect = s => document.querySelector(s)?.getBoundingClientRect();
        const name = rect('.site-footer strong'), visits = rect('.visit-count');
        const action = rect('#star-motion'), right = rect('.site-footer p');
        const center = r => r.top + r.height / 2;
        return {
          text: document.querySelector('.visit-count')?.firstChild.data ?? null,
          aligned: !visits || (name.right < visits.left && Math.abs(center(name) - center(visits)) < 1),
          action: action.height >= 44 && Math.abs(center(right) - center(action)) < 1,
          separate: innerWidth < 621 ? (visits || name).bottom <= action.top + .1 :
            (visits || name).right < right.left && Math.abs(center(right) - center(name)) < 1,
          overflow: document.documentElement.scrollWidth > innerWidth || action.right > innerWidth,
          shift: window.shifts, tracker: !!document.querySelector('[data-goatcounter]')
        };
      });
      assert.equal(info.text, count === null ? null : count.toLocaleString('en-US') + (count === 1 ? ' visit' : ' visits'));
      assert(info.aligned && info.action && info.separate && !info.overflow && !info.tracker && info.shift < .01,
        JSON.stringify({ width, count, ...info }));
      if (shots && [1440, 390, 375].includes(width) && [null, 1248].includes(count)) {
        const h = width < 400 ? 255 : 200;
        const clip = { x: 0, y: height - h, width, height: h };
        const stem = path.join(shots, (count ? 'on-' : 'off-') + width);
        await page.screenshot({ path: stem + '.png', clip });
        if (count && width === 1440) {
          await page.locator('.visit-count').hover();
          await page.waitForSelector('#visit-tip');
          await page.screenshot({ path: stem + '-tooltip.png', clip });
          await page.mouse.move(0, 0);
        }
      }
    }
    if (count !== null) {
      await page.locator('#star-motion').focus();
      await page.keyboard.press('Shift+Tab');
      await page.waitForSelector('#visit-tip');
      assert.equal(await page.locator('#visit-tip').textContent(),
        'Homepage visits since ' + (count === 1248 ? 'December 2026' : 'March 2025'));
      await page.keyboard.press('Escape');
      assert(!await page.locator('#visit-tip').isVisible());
    }
  }
  console.log(counts.length * widths.length, 'footer cases passed including overflow, alignment, fallback and layout shifts.');
  await page.route('**/homepage-visits.json', route => route.fulfill({ body: 'invalid' }));
  await page.reload();
  await page.waitForSelector('#blog-star a');
  assert.equal(await page.locator('.visit-count').count(), 0);
  await page.unroute('**/homepage-visits.json');
}

// The tracker is never attached to the document. Supply a fake browser and mock
// the official API so production path and privacy checks can be exercised offline.
async function analytics(page) {
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto(base + 'gold/');
  await page.waitForSelector('.recent');
  await page.waitForSelector('.visit-count');
  if (shots) {
    await page.evaluate(() => document.querySelectorAll('img').forEach(i => i.loading = 'eager'));
    await page.waitForFunction(() => [...document.images].every(img => img.naturalWidth));
    await page.screenshot({ path: path.join(shots, 'gold-full.png'), fullPage: true });
    const top = await page.evaluate(() => {
      const y = Math.max(...[...document.querySelectorAll('.recent')].map(a => a.getBoundingClientRect().top));
      return Math.floor(y - 75);
    });
    const height = await page.evaluate(() => document.documentElement.scrollHeight);
    await page.screenshot({ path: path.join(shots, 'gold-footer.png'), fullPage: true,
      clip: { x: 0, y: top, width: 1440, height: height - top } });
  }
  const result = await page.evaluate(source => {
    const origin = 'https://meiling-fdu.github.io';
    function setup(url, prefs = {}, code = 'unit-test') {
      const location = new URL(url);
      const win = {};
      win.top = win;
      const events = new EventTarget(), footer = document.createElement('footer');
      const calls = [], scripts = [];
      const doc = {
        currentScript: { dataset: { siteCode: code } },
        visibilityState: 'visible', referrer: 'https://source.test/path?secret=1',
        querySelector: s => s === '.site-footer' ? footer : null,
        createElement: name => document.createElement(name),
        head: { append: el => scripts.push(el) },
        addEventListener: events.addEventListener.bind(events),
        removeEventListener: events.removeEventListener.bind(events)
      };
      const run = new Function('window', 'document', 'navigator', 'location', 'fetch', source);
      for (let i = 0; i < 2; i++) run(win, doc, prefs, location, async () => ({ ok: false }));
      if (scripts.length) {
        const gc = win.goatcounter;
        if (!gc.no_events || !gc.no_onload || !scripts[0].async) throw Error('Unexpected automatic tracking');
        gc.get_data = x => ({ p: x.path, e: x.event, r: x.referrer, t: x.title, b: 0, q: location.search, s: [99, 99] });
        gc.count = x => calls.push(gc.get_data(x));
        scripts[0].dispatchEvent(new Event('load'));
        scripts[0].dispatchEvent(new Event('load'));
        events.dispatchEvent(new Event('visibilitychange'));
      }
      return { events, calls, scripts };
    }
    for (const [url, prefs, code] of [
      [origin + '/', {}, ''], [origin + '/', { doNotTrack: '1' }], [origin + '/', { globalPrivacyControl: true }],
      [origin + '/', { webdriver: true }], [origin + '/synthetic-image-research-map/web/'],
      [origin + '/gold/'], [origin + '/counter-off/'], [origin + '/previous/'],
      ['file:///index.html'], ['http://localhost:8037/'], ['https://staging.test/']
    ]) {
      if (setup(url, prefs, code).scripts.length) throw Error('Tracking guard failed');
    }
    const { events, calls, scripts } = setup(origin + '/index.html?private=1#fragment');
    if (scripts.length !== 1 || calls.length !== 1 || setup(origin + '/').calls.length !== 1)
      throw Error('Duplicate initialization');
    function activate(a, type = 'click', button = 0) {
      const event = new MouseEvent(type, { button, cancelable: true });
      Object.defineProperty(event, 'target', { value: a });
      const before = calls.length;
      if (!events.dispatchEvent(event) || calls.length > before + 1) throw Error('Click intercepted or duplicated');
      return calls.length === before ? null : calls.at(-1).p;
    }
    const view = calls[0];
    const labels = [...document.querySelectorAll('a:not(.spark)')].map(a => {
      const link = a.cloneNode(true);
      link.href = new URL(a.getAttribute('href'), origin);
      if (a.closest('.publication-title')) link.classList.add('fixture-title');
      const parent = document.createElement('div');
      if (link.classList.contains('fixture-title')) parent.className = 'publication-title';
      parent.append(link);
      return activate(link);
    });
    const random = document.querySelector('#blog-star a'), recent = document.querySelector('.recent');
    labels.push(activate(random), activate(recent), activate(random, 'auxclick', 1));
    if (activate(recent, 'mouseover') || activate(random, 'auxclick', 2)) throw Error('Unwanted event');
    return { view, labels: labels.filter(Boolean), calls };
  }, script);
  assert.deepEqual(result.view, { p: '/', e: false, b: 0, r: 'https://source.test', t: 'Homepage' });
  for (const call of result.calls.slice(1)) {
    assert.deepEqual(call, { p: call.p, e: true, b: 0, r: '', t: call.p });
    assert.match(call.p, /^[a-z0-9-]+$/);
  }
  const expected = [
    ...Array(3).fill('advisor-google-scholar'), 'profile-google-scholar', 'profile-github',
    'profile-linkedin', 'blog-profile', 'profile-huggingface', 'arxiv-hierasia-bench', 'arxiv-refprint',
    'paper-resynthesis', 'paper-attribution-survey', 'paper-detection-survey', 'paper-realworld-benchmark',
    'profile-google-scholar', 'paper-hierasia-bench', 'arxiv-hierasia-bench', 'dataset-hierasia-bench',
    'paper-refprint', 'arxiv-refprint', 'code-refprint', 'dataset-bc-attr-6', 'dataset-coco-attr',
    'slides-refprint', 'paper-resynthesis', 'paper-resynthesis', 'paper-attribution-survey',
    'paper-attribution-survey', 'paper-realworld-benchmark', 'paper-realworld-benchmark',
    'arxiv-realworld-benchmark', 'paper-detection-survey', 'paper-detection-survey', 'arxiv-hierasia-bench',
    'dataset-hierasia-bench', 'research-map', 'code-research-map', 'slides-refprint',
    'blog-random-star', 'blog-gold-star', 'blog-random-star'
  ];
  assert.deepEqual(result.labels, expected);
  console.log('Pageview, guard, privacy and event tests passed.', new Set(expected).size, 'event names.');
}

(async () => {
  const b = await chromium.launch({ channel: 'chrome' });
  try {
    const ctx = await b.newContext();
    const page = await ctx.newPage(), errors = [];
    page.setDefaultTimeout(5000);
    await ctx.route('**/*', r => {
      if (r.request().url().startsWith(base)) return r.continue();
      errors.push('Unexpected external request');
      return r.abort();
    });
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
    await page.addInitScript(() => {
      window.shifts = 0;
      new PerformanceObserver(list => {
        for (const e of list.getEntries()) if (!e.hadRecentInput) window.shifts += e.value;
      }).observe({ type: 'layout-shift', buffered: true });
    });
    await layouts(page);
    await analytics(page);
    assert.deepEqual(errors, []);
    console.log('No external requests or console errors.');
  } finally {
    await b.close();
  }
})();
