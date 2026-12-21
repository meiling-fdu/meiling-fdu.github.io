(() => {
  const list = document.querySelector('.news-list');
  const items = [...list.children];
  // Prefer the first entry when two items share a date.
  const dates = [...list.querySelectorAll('time')];
  const latest = dates.reduce((a, b) => !a || b.dateTime > a.dateTime ? b : a, null);
  if (latest) {
    const star = document.createElement('span');
    star.className = 'news-star';
    star.setAttribute('aria-hidden', 'true');
    latest.append(star);
  }
  if (items.length > 6) {
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'news-more';
    toggle.setAttribute('aria-controls', list.id);
    function expand(open) {
      items.slice(6).forEach(item => { item.hidden = !open; });
      toggle.setAttribute('aria-expanded', String(open));
      toggle.textContent = open ? 'Show less' : 'View all news';
    }
    toggle.addEventListener('click', () => expand(toggle.getAttribute('aria-expanded') !== 'true'));
    expand(false);
    list.after(toggle);
  }

  const nav = document.querySelector('.site-nav');
  const links = [...nav.querySelectorAll('a')];
  const sections = links.map(link => document.getElementById(link.hash.slice(1)));
  const button = document.querySelector('.back-top');
  const root = document.documentElement;
  const footer = document.querySelector('.site-footer');
  let starts, thresholds, limit, active, frame;
  let anchor = location.hash;
  button.inert = true;
  button.hidden = false;

  function measure() {
    const offset = nav.offsetHeight;
    if (getComputedStyle(nav).position === 'sticky') root.style.setProperty('--nav-height', offset + 'px');
    starts = sections.map(section => section.offsetTop - offset);
    limit = root.scrollHeight - innerHeight;
    // Short sections near the end may never reach the navigation bar.
    thresholds = starts.map((start, i) =>
      Math.min(start, Math.max(0, limit - (links.length - i - 1) * Math.min(160, innerHeight / 5))));
    update();
  }

  function update() {
    frame = 0;
    const y = scrollY;
    let index = 0;
    thresholds.forEach((start, i) => { if (y > 0 && y >= start - 2) index = i; });
    if (limit > 0 && y >= limit - 2) {
      // The last two anchors can share a scroll position on tall screens.
      const target = links.findIndex(link => link.hash === anchor);
      index = target >= 0 && starts[target] >= limit - 2 ? target : links.length - 1;
    }
    if (active !== index) {
      links[active]?.removeAttribute('aria-current');
      links[index].setAttribute('aria-current', 'location');
      active = index;
    }

    const visible = y >= innerHeight;
    if (visible !== button.classList.contains('visible')) {
      button.inert = !visible;
      button.classList.toggle('visible', visible);
    }
  }

  button.addEventListener('click', () => {
    anchor = links[0].hash;
    if (location.hash) history.replaceState(history.state, '', anchor);
    links[0].focus({ preventScroll: true });
    window.scrollTo({ top: 0 });
  });
  nav.addEventListener('click', event => {
    const link = event.target.closest('a');
    if (link) anchor = link.hash;
  });
  window.addEventListener('scroll', () => {
    if (!frame) frame = requestAnimationFrame(update);
  }, { passive: true });
  window.addEventListener('hashchange', () => { anchor = location.hash; update(); });
  window.addEventListener('scrollend', () => { if (scrollY < limit - 2) anchor = ''; });
  window.addEventListener('resize', measure);
  const observer = new ResizeObserver(measure);
  [nav, ...sections, footer].forEach(el => observer.observe(el));
  measure();
})();
