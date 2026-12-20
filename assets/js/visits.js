(() => {
  const footer = document.querySelector('.site-footer');
  if (!footer || footer.dataset.visitsReady) return;
  footer.dataset.visitsReady = 'true';

  // The static total is independent of tracking, consent preferences and blockers.
  function display(data) {
    if (!Number.isSafeInteger(data?.count) || data.count < 0 ||
        !/^\d{4}-\d{2}-\d{2}$/.test(data.start)) return;
    const start = new Date(data.start + 'T00:00:00Z');
    if (!Number.isFinite(+start) || start > Date.now() ||
        start.toISOString().slice(0, 10) !== data.start) return;

    const visits = document.createElement('span');
    visits.className = 'visit-count';
    visits.tabIndex = 0;
    visits.textContent = data.count.toLocaleString('en-US') + (data.count === 1 ? ' visit' : ' visits');
    const tip = document.createElement('span');
    tip.id = 'visit-tip';
    tip.role = 'tooltip';
    tip.textContent = 'Homepage visits since ' + start.toLocaleDateString('en-US', {
      month: 'long', year: 'numeric', timeZone: 'UTC'
    });
    visits.setAttribute('aria-describedby', tip.id);
    visits.append(tip);
    visits.addEventListener('mouseenter', () => visits.classList.remove('dismissed'));
    visits.addEventListener('focus', () => visits.classList.remove('dismissed'));
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') visits.classList.add('dismissed');
    });
    footer.querySelector('strong').after(visits);
  }

  if (location.protocol !== 'file:') {
    fetch('assets/data/homepage-visits.json', { credentials: 'omit' })
      .then(response => response.ok ? response.json() : null)
      .then(display)
      .catch(() => {}); // No total or separator on failure.
  }

  const code = document.currentScript.dataset.siteCode;
  function allowed() {
    return location.origin === 'https://meiling-fdu.github.io' &&
      ['/', '/index.html'].includes(location.pathname) && window.top === window &&
      !navigator.globalPrivacyControl && !['1', 'yes'].includes(navigator.doNotTrack) &&
      window.doNotTrack !== '1' && !navigator.webdriver;
  }
  if (!allowed() || !code || !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(code) ||
      window.goatcounter || document.querySelector('script[data-goatcounter]')) return;

  // Only fixed labels leave the page. Never derive event names from link text or URLs.
  const events = new Map([
    ['https://github.com/meiling-fdu', 'profile-github'],
    ['https://www.linkedin.com/in/meiling-li-fdu/', 'profile-linkedin'],
    ['https://huggingface.co/Meilinger00', 'profile-huggingface'],
    ['https://blog.csdn.net/qq_36332660', 'blog-profile'],
    ['https://meiling-fdu.github.io/synthetic-image-research-map/web/', 'research-map'],
    ['https://github.com/meiling-fdu/synthetic-image-research-map', 'code-research-map'],
    ['https://github.com/meiling-fdu/RefPrint', 'code-refprint'],
    ['https://huggingface.co/datasets/Meilinger00/HieraSIA-Bench', 'dataset-hierasia-bench'],
    ['https://huggingface.co/datasets/Meilinger00/BC-Attr-6', 'dataset-bc-attr-6'],
    ['https://huggingface.co/datasets/Meilinger00/COCO-Attr', 'dataset-coco-attr'],
    ['https://meiling-fdu.github.io/assets/files/wifs2026-refprint-slides.pdf', 'slides-refprint'],
    ['https://arxiv.org/abs/2612.16110', 'arxiv-hierasia-bench'],
    ['https://arxiv.org/abs/2607.12052', 'arxiv-refprint'],
    ['https://arxiv.org/abs/2509.09172', 'arxiv-realworld-benchmark'],
    ['https://doi.org/10.1109/OJSP.2026.3710125', 'paper-resynthesis'],
    ['https://zenodo.org/records/20814592', 'paper-attribution-survey'],
    ['https://openaccess.thecvf.com/content/ICCV2025/html/Li_Bridging_the_Gap_Between_Ideal_and_Real-world_Evaluation_Benchmarking_AI-Generated_ICCV_2025_paper.html', 'paper-realworld-benchmark'],
    ['https://www.cjig.cn/en/article/doi/10.11834/jig.250053/', 'paper-detection-survey']
  ]);
  function classify(a) {
    if (a.classList.contains('spark')) {
      return a.classList.contains('recent') ? 'blog-gold-star' : 'blog-random-star';
    }
    if (a.hostname === 'scholar.google.com') {
      if (a.classList.contains('advisor-link')) return 'advisor-google-scholar';
      return 'profile-google-scholar';
    }
    const name = events.get(a.origin + a.pathname);
    if (name?.startsWith('arxiv-') && a.closest('.publication-title')) {
      return name.replace('arxiv-', 'paper-');
    }
    return name;
  }

  function source() {
    try {
      const url = new URL(document.referrer);
      if (['https:', 'http:'].includes(url.protocol) && url.origin !== location.origin) {
        return url.origin;
      }
    } catch { /* Direct navigation. */ }
    return '';
  }

  window.goatcounter = { no_onload: true, no_events: true };
  const script = document.createElement('script');
  script.async = true;
  script.crossOrigin = 'anonymous';
  script.referrerPolicy = 'no-referrer';
  script.dataset.goatcounter = 'https://' + code + '.goatcounter.com/count';
  script.src = 'https://gc.zgo.at/count.v5.js';
  script.integrity = 'sha384-atnOLvQb9t+jTSipvd75X2yginT4PjVbqDdlJAmxMm+wYElFmeR6EmLP5bYeoRVQ';
  script.addEventListener('load', () => {
    const gc = window.goatcounter;
    if (!gc?.get_data || !gc.count) return;
    // v5 adds location.search even with a fixed path. Omit it and screen dimensions.
    const original = gc.get_data;
    gc.get_data = vars => {
      const { p, r, t, e, b } = original(vars);
      return { p, r, t, e, b };
    };
    function send(path, event) {
      if (!allowed()) return;
      try {
        gc.count({ path, event, title: event ? path : 'Homepage', referrer: event ? '' : source() });
      } catch { /* Storage or beacon access may be blocked. */ }
    }
    function engagement(e) {
      if (e.button !== (e.type === 'auxclick' ? 1 : 0)) return;
      const link = e.target.closest('a[href]');
      const label = link && classify(link);
      if (label) send(label, true);
    }
    function start() {
      if (document.visibilityState !== 'visible') return;
      document.removeEventListener('visibilitychange', start);
      send('/', false);
      document.addEventListener('click', engagement, true);
      document.addEventListener('auxclick', engagement, true);
    }
    document.addEventListener('visibilitychange', start);
    start();
  }, { once: true });
  document.head.append(script);
})();
