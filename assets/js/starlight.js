(() => {
  const base = 'https://blog.csdn.net/qq_36332660/article/details/';
  const week = 168 * 3600 * 1000;
  const colors = ['#6d65b5', '#9081c3', '#5d90c9', '#6b75ba', '#8b7bbd',
    '#699dcc', '#ac84ba', '#798bcc', '#766bb6'];
  const random = (min, max) => min + Math.random() * (max - min);
  const spiky = '<path d="M12 .35C13.55 9.1 14.35 10.1 22.7 12 14.35 13.55 13.55 14.9 12 23.65 10.45 14.9 9.65 13.55 1.3 12 9.65 10.1 10.45 9.1 12 .35Z"/>';
  const slim = '<path d="M12 -.6C12.95 9 13.4 10.85 22.8 12 13.4 13.15 12.95 15 12 24.6 11.05 15 10.6 13.15 1.2 12 10.6 10.85 11.05 9 12 -.6Z"/>';
  const duo = '<g transform="translate(-1.4 1.8) scale(.84)">'+spiky+'</g><path class="twin" d="M19 -.8Q19.8 3.3 23.5 4Q19.8 4.5 19 8.8Q18.2 4.5 14.5 4Q18.2 3.3 19 -.8Z"/><circle cx="20" cy="17.6" r="1.3"/>';

  // Sample each margin separately, reserving a 44px hit area around every center.
  function scatter(width, height, count, nearTop) {
    const points = [];
    const edge = Math.min(33, Math.max(24, (width - 52) / 2));
    for (let i = 0; i < count; i++) {
      let placed = false;
      for (let attempt = 0; attempt < 140; attempt++) {
        const x = random(edge, width - edge);
        const y = nearTop && !i ? random(65, Math.min(290, innerHeight * .65))
          : random(36, height - 36);
        if (points.every(([u, v]) => Math.hypot(u - x, v - y) > 60 &&
          (Math.abs(u - x) >= 45 || Math.abs(v - y) >= 45))) {
          points.push([x, y]);
          placed = true;
          break;
        }
      }
      if (!placed) {
        // Fallback for narrow margins with little room left for rejection sampling.
        const gap = (height - 72) / count;
        const jitter = Math.max(0, (gap - 60) / 2);
        return Array.from({ length: count }, (_, j) =>
          [random(edge, width - edge), 36 + (j + .5) * gap + random(-jitter, jitter)]);
      }
    }
    return points.sort((a, b) => a[1] - b[1]);
  }

  function mount(posts) {
    const sky = document.createElement('div');
    sky.id = 'sky';
    const tip = document.createElement('div');
    tip.id = 'sky-tip';
    tip.setAttribute('aria-hidden', 'true');
    tip.innerHTML = 'Random post · <span lang="zh-CN">中文</span> ↗';
    document.body.append(sky, tip);
    const motion = document.querySelector('#star-motion');
    const reduce = matchMedia('(prefers-reduced-motion: reduce)');
    const storageKey = 'starlight:' + new URL('.', location.href).pathname;
    let paused = false;
    let used = new Set();
    try {
      used = new Set(JSON.parse(sessionStorage.getItem(storageKey) || '[]'));
      paused = sessionStorage.getItem('stars-paused') === 'true';
    } catch { /* Session storage can be disabled. */ }

    function setMotion() {
      document.body.classList.toggle('stars-paused', paused || document.hidden);
      motion.textContent = paused ? 'Resume stars' : 'Pause stars';
    }
    motion.hidden = false;
    motion.onclick = () => {
      paused = !paused;
      setMotion();
      try { sessionStorage.setItem('stars-paused', String(paused)); } catch {}
    };
    setMotion();

    let tipTimer;
    function hide() {
      clearTimeout(tipTimer);
      tip.classList.remove('visible');
    }
    function show(link, delay) {
      hide();
      tipTimer = setTimeout(() => {
        tip.firstChild.data = link.classList.contains('recent') ? 'New post · ' : 'Random post · ';
        const box = link.getBoundingClientRect();
        const x = box.left + (box.width - tip.offsetWidth) / 2;
        const y = box.top - tip.offsetHeight - 2;
        tip.style.left = Math.max(9, Math.min(innerWidth - tip.offsetWidth - 9, x)) + 'px';
        tip.style.top = (y > 5 ? y : box.bottom + 3) + 'px';
        tip.classList.add('visible');
      }, delay);
    }
    addEventListener('scroll', hide, { passive: true });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') hide(); });

    let pool = [];
    let randomLinks = [];
    function saveHistory() {
      try { sessionStorage.setItem(storageKey, JSON.stringify([...used])); } catch {}
    }

    function deal(last) {
      let choices = pool.filter(p => !used.has(p.id));
      if (!choices.length) {
        pool.forEach(p => used.delete(p.id));
        choices = pool.slice();
        saveHistory();
      }
      for (let i = choices.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [choices[i], choices[j]] = [choices[j], choices[i]];
      }
      // Avoid an immediate repeat on the first draw of a fresh cycle.
      if (choices.length > randomLinks.length && last) {
        const previous = choices.findIndex(p => p.id === last);
        if (previous >= 0) choices.push(...choices.splice(previous, 1));
      }
      randomLinks.forEach((a, i) => {
        const post = choices[i % choices.length];
        a.href = post.url;
        a.dataset.id = post.id;
      });
    }

    function openPost(event) {
      if (event.type === 'auxclick' && event.button !== 1) return;
      const link = event.currentTarget;
      used.add(link.dataset.id);
      saveHistory();
      hide();
      if (!paused && !reduce.matches) {
        for (let i = 0; i < 6; i++) {
          const bit = document.createElement('i');
          bit.style.setProperty('--a', (i * 60 + random(0, 24)) + 'deg');
          bit.style.setProperty('--r', -random(17, 33) + 'px');
          link.append(bit);
          setTimeout(() => bit.remove(), 680);
        }
      }
      // Let the browser follow the original anchor before replacing its destination.
      setTimeout(deal, 0, link.dataset.id);
    }

    function star(shape, size, color, post) {
      const a = document.createElement('a');
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.className = post ? 'spark recent' : 'spark';
      if (post) {
        a.href = post.url;
        a.dataset.id = post.id;
      } else {
        a.setAttribute('aria-label', 'Read a random blog post in Chinese on CSDN (opens in a new tab)');
        a.style.setProperty('--dia', size + 'px');
        a.style.setProperty('--hue', color);
      }
      a.style.setProperty('--time', random(3.6, 7.2).toFixed(2) + 's');
      a.style.setProperty('--offset', -random(0, 9) + 's');
      a.innerHTML = '<span class="orbit" aria-hidden="true"><svg viewBox="0 0 24 24" fill="currentColor">' +
        shape + '</svg></span>';
      a.onclick = a.onauxclick = openPost;
      a.onmouseenter = () => show(a, 390);
      a.onmouseleave = a.onblur = hide;
      a.onfocus = () => { if (a.matches(':focus-visible')) show(a, 40); };
      return a;
    }

    const little = star(duo, 20, '#7666b3');
    document.querySelector('#blog-star').append(little);
    const main = document.querySelector('main');
    let layoutKey;
    let refresh;
    function draw() {
      const width = document.documentElement.clientWidth;
      const height = document.body.offsetHeight;
      const wing = main.getBoundingClientRect().left;
      const now = Date.now();
      const recent = posts.filter(p => now >= p.time && now < p.time + week);
      const key = [width, height, ...recent.map(p => p.id)].join('/');
      clearTimeout(refresh);
      const next = Math.min(...posts.map(p => p.time > now ? p.time :
        p.time + week > now ? p.time + week : Infinity));
      if (isFinite(next)) refresh = setTimeout(draw, Math.min(next - now, 2147483647));

      if (layoutKey === key) return;
      layoutKey = key;
      hide();
      sky.replaceChildren();
      randomLinks = [little];
      pool = width < 1110 ? posts : posts.filter(p => !recent.includes(p));
      if (!pool.length) pool = posts;
      if (width >= 1110) {
        sky.style.setProperty('--wing', wing + 'px');
        const density = Math.round(height / 98 * Math.min(1.55, (wing / 212) ** .65) * 2);
        const total = Math.max(density, recent.length);
        const firstSide = recent.length === total ? 0 : Math.floor(Math.random() * 2);
        // Leave the fixed button a clear path without changing star density.
        const gutter = parseFloat(getComputedStyle(main).getPropertyValue('--back-top-gutter')) || 0;
        for (const side of [0, 1]) {
          const count = side ? Math.floor(total / 2) : Math.ceil(total / 2);
          const gold = recent.filter((_, i) => (i + firstSide) % 2 === side);
          const inset = side ? gutter : 0;
          const points = scatter(wing - inset, height, count, gold.length > 0);
          let lastLarge = 0;
          const featured = new Map(gold.map((p, i) => [Math.floor(i * count / gold.length), p]));
          points.forEach(([x, y], i) => {
            const post = featured.get(i);
            const coin = Math.random();
            const hero = post || y - lastLarge > 420 || (i === 1 && wing > 90) || coin < .16;
            if (hero) lastLarge = y;
            const size = hero ? random(21, 28) : coin < .53 ? random(12.5, 18.5) : random(7.5, 12.2);
            const shape = hero ? (Math.random() > .26 ? duo : spiky) : (Math.random() > .5 ? slim : spiky);
            const a = star(shape, size, colors[Math.floor(Math.random() * colors.length)], post);
            a.style.left = (side ? width - inset - x : x) + 'px';
            a.style.top = y + 'px';
            if (post) {
              const number = recent.indexOf(post) + 1;
              a.setAttribute('aria-label', 'Read new post ' + number + ' of ' + recent.length +
                ' in Chinese on CSDN (opens in a new tab)');
            } else {
              a.tabIndex = -1;
              a.setAttribute('aria-hidden', 'true');
              randomLinks.push(a);
            }
            sky.append(a);
          });
        }
      }
      deal();
    }
    new ResizeObserver(draw).observe(document.body);
    document.addEventListener('visibilitychange', () => {
      setMotion();
      if (!document.hidden) draw();
    });
    draw();
  }

  fetch('assets/data/csdn-posts.json', { credentials: 'omit' })
    .then(response => response.ok ? response.json() : [])
    .catch(() => [])
    .then(data => {
      if (!Array.isArray(data)) return;
      const posts = new Map();
      for (const p of data) {
        if (p?.available === true && /^[1-9]\d*$/.test(p.id) && p.url === base + p.id) {
          posts.set(p.id, { ...p, time: Date.parse(p.published) });
        }
      }
      if (posts.size) mount([...posts.values()]);
    });
})();
