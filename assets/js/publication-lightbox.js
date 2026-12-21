(() => {
  const dialog = document.querySelector('#figure-viewer');
  if (!dialog?.showModal) return; // Ordinary image links still work.
  const stage = dialog.querySelector('.figure-stage');
  const status = stage.querySelector('[role=status]');
  const caption = dialog.querySelector('#figure-caption');
  const count = dialog.querySelector('#figure-count');
  const controls = [...dialog.querySelectorAll('button')];
  const figures = [];
  const pointers = new Map();
  const maxZoom = 6;
  let current, opener, scrollX, scrollY, backgroundPress;
  let scale = 1, x = 0, y = 0, width, height, frame;

  for (const entry of document.querySelectorAll('.publication-entry')) {
    const image = entry.querySelector('img.publication-thumbnail');
    const title = entry.querySelector('.publication-title')?.textContent.trim();
    if (!image || !title) continue;
    let link = image.closest('a.figure-link');
    if (!link) {
      link = document.createElement('a');
      link.className = 'figure-link';
      link.href = image.src;
      image.before(link);
      link.append(image);
    }
    const index = figures.length;
    figures.push({ image, title, link, loading: image.loading, style: image.getAttribute('style') });
    link.setAttribute('aria-haspopup', 'dialog');
    link.setAttribute('aria-label', 'Enlarge figure: ' + title);
    link.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      opener = link;
      scrollX = window.scrollX;
      scrollY = window.scrollY;
      document.documentElement.classList.add('figure-open');
      dialog.showModal();
      show(index);
    });
    link.addEventListener('keydown', event => {
      if (event.key === ' ') {
        event.preventDefault();
        if (!event.repeat) link.click();
      }
    });
    function loaded() {
      if (current?.image === image && !current.detail) fit();
    }
    image.addEventListener('load', loaded);
    image.addEventListener('error', loaded);
  }

  const clamp = (value, limit) => Math.max(-limit, Math.min(limit, value));
  function render() {
    x = clamp(x, Math.max(0, (width * scale - frame.width) / 2));
    y = clamp(y, Math.max(0, (height * scale - frame.height) / 2));
    (current.detail || current.image).style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + scale + ')';
    stage.classList.toggle('zoomed', scale > 1);
    for (const button of controls) {
      const action = button.dataset.action;
      const disabled = (action === 'in' && scale === maxZoom) ||
        (['out', 'fit'].includes(action) && scale === 1);
      button.setAttribute('aria-disabled', String(disabled));
    }
  }

  function fit(reset = true) {
    if (!current) return;
    frame = stage.getBoundingClientRect();
    const image = current.detail || current.image;
    const ready = image.complete && image.naturalWidth;
    status.textContent = ready ? '' : image.complete ? 'Figure unavailable' : 'Loading figure…';
    image.style.visibility = ready ? 'visible' : 'hidden';
    // Reserve the final geometry while the thumbnail is on screen.
    const sourceWidth = Number(current.link.dataset.fullWidth) || image.naturalWidth;
    const sourceHeight = Number(current.link.dataset.fullHeight) || image.naturalHeight;
    const ratio = Math.min(1, frame.height / (sourceHeight || 1),
      Math.min(frame.width, innerWidth > 900 ? innerWidth * .9 : frame.width) / (sourceWidth || 1));
    width = sourceWidth * ratio;
    height = sourceHeight * ratio;
    image.style.width = width + 'px';
    image.style.height = height + 'px';
    if (reset) {
      pointers.clear();
      scale = 1;
      x = y = 0;
    }
    render();
  }

  // Move the original node. Its link reserves the thumbnail's exact space.
  function restore() {
    if (!current) return;
    const { link, image, loading, style, detail } = current;
    detail?.remove();
    if (style === null) image.removeAttribute('style');
    else image.setAttribute('style', style);
    image.loading = loading;
    link.append(image);
    current = null;
    pointers.clear();
  }

  function show(index) {
    restore();
    current = { ...figures[index], index };
    caption.textContent = current.title;
    count.textContent = (index + 1) + ' / ' + figures.length;
    current.image.loading = 'eager';
    stage.append(current.image);
    fit();
    const selected = current;
    if (selected.link.href !== selected.image.src) {
      requestAnimationFrame(() => loadDetail(selected));
    }
  }

  async function loadDetail(selected) {
    if (selected !== current) return;
    const detail = new Image();
    detail.alt = selected.image.alt;
    detail.src = selected.link.href;
    try {
      await detail.decode();
    } catch {
      return; // Keep the complete thumbnail, including on a corrupt response.
    }
    if (selected !== current) return;
    selected.pending = detail;
    revealDetail();
  }

  function revealDetail() {
    // Keep pointer capture on the preview until the last finger is lifted.
    if (!current?.pending || pointers.size) return;
    current.detail = current.pending;
    current.pending = null;
    current.image.replaceWith(current.detail);
    fit(false);
  }

  function close() {
    if (!dialog.open) return;
    restore();
    dialog.close();
    document.documentElement.classList.remove('figure-open');
    opener.focus({ preventScroll: true });
    window.scrollTo({ left: scrollX, top: scrollY, behavior: 'instant' });
  }

  // Keep the point under the cursor or pinch midpoint stationary while scaling.
  function zoom(next, originX = 0, originY = 0, dx = 0, dy = 0) {
    if (!width) return;
    next = Math.max(1, Math.min(maxZoom, next));
    x = originX + dx + (x - originX) * next / scale;
    y = originY + dy + (y - originY) * next / scale;
    scale = next;
    render();
  }

  function act(action) {
    const { index } = current;
    switch (action) {
      case 'close': close(); break;
      case 'prev': show((index + figures.length - 1) % figures.length); break;
      case 'next': show((index + 1) % figures.length); break;
      case 'in': zoom(scale * 1.5); break;
      case 'out': zoom(scale / 1.5); break;
      case 'fit': fit(); break;
    }
  }

  for (const button of controls) button.addEventListener('click', () => act(button.dataset.action));
  dialog.addEventListener('cancel', event => { event.preventDefault(); close(); });
  dialog.addEventListener('keydown', event => {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.key === 'Tab') {
      event.preventDefault();
      const next = controls.indexOf(document.activeElement) + (event.shiftKey ? -1 : 1);
      controls[(next + controls.length) % controls.length].focus();
      return;
    }
    const action = { ArrowLeft: 'prev', ArrowRight: 'next', '+': 'in', '=': 'in', '-': 'out', '0': 'fit' }[event.key];
    if (action) {
      event.preventDefault();
      act(action);
    }
  });

  const empty = target => target === stage || target === dialog || target.classList.contains('figure-top');
  dialog.addEventListener('pointerdown', event => {
    backgroundPress = event.isPrimary && event.button === 0 && empty(event.target) ? event : null;
  });
  dialog.addEventListener('click', event => {
    if (backgroundPress && empty(event.target) &&
        Math.hypot(event.clientX - backgroundPress.clientX, event.clientY - backgroundPress.clientY) < 6) close();
    backgroundPress = null;
  });

  function point(event) {
    return { x: event.clientX - frame.left - frame.width / 2, y: event.clientY - frame.top - frame.height / 2 };
  }
  stage.addEventListener('wheel', event => {
    if (event.ctrlKey || event.metaKey || event.target !== (current.detail || current.image)) return;
    event.preventDefault();
    const p = point(event);
    zoom(scale * Math.exp(-clamp(event.deltaY * (event.deltaMode ? .04 : .002), .55)), p.x, p.y);
  }, { passive: false });
  stage.addEventListener('dblclick', event => {
    if (event.target !== (current.detail || current.image)) return;
    const p = point(event);
    zoom(scale > 1 ? 1 : 2, p.x, p.y);
  });
  stage.addEventListener('dragstart', event => event.preventDefault());
  stage.addEventListener('pointerdown', event => {
    if (event.target !== (current.detail || current.image) || event.button !== 0 || pointers.size >= 2) return;
    pointers.set(event.pointerId, point(event));
    event.target.setPointerCapture(event.pointerId);
  });
  function gesture() {
    const [a, b = a] = pointers.values();
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, distance: Math.hypot(a.x - b.x, a.y - b.y) };
  }
  stage.addEventListener('pointermove', event => {
    if (!pointers.has(event.pointerId)) return;
    const before = gesture();
    pointers.set(event.pointerId, point(event));
    const after = gesture();
    zoom(before.distance ? scale * after.distance / before.distance : scale,
      before.x, before.y, after.x - before.x, after.y - before.y);
  });
  for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    stage.addEventListener(name, event => {
      pointers.delete(event.pointerId);
      revealDetail();
    });
  }
  // The first observation can arrive after the user has already zoomed.
  new ResizeObserver(() => {
    if (!current) return;
    const next = stage.getBoundingClientRect();
    if (next.width !== frame.width || next.height !== frame.height) fit();
    else frame = next;
  }).observe(stage);
})();
