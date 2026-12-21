(() => {
  const figures = document.querySelector('.map-figures');
  if (!figures) return;
  const stats = figures.querySelector('dl');
  const keys = ['papers', 'published_papers', 'paper_institution_links'];

  function valid(data) {
    return data?.schema_version === 1 && Object.keys(data).length === 6 &&
      keys.every(key => Number.isSafeInteger(data[key]) && data[key] > 0) &&
      data.published_papers <= data.papers &&
      typeof data.source_commit === 'string' && /^[a-f0-9]{40}$/.test(data.source_commit) &&
      typeof data.updated_at === 'string' && Number.isFinite(Date.parse(data.updated_at)) &&
      new Date(data.updated_at).toISOString().replace('.000Z', 'Z') === data.updated_at;
  }

  async function display() {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8000);
    try {
      if (location.protocol === 'file:') return;
      const response = await fetch('assets/data/research-map-stats.json', {
        credentials: 'omit', mode: 'same-origin', signal: controller.signal
      });
      if (!response.ok) return;
      const data = await response.json();
      if (!valid(data)) return;
      const numbers = new Intl.NumberFormat('en-US');
      stats.querySelectorAll('dd').forEach((element, i) => {
        element.textContent = numbers.format(data[keys[i]]);
      });
      const longest = Math.max(...keys.map(key => numbers.format(data[key]).length));
      if (longest > 5) {
        stats.style.setProperty('--digits', longest);
        stats.classList.add('long');
      }
      stats.classList.add('ready');
    } catch {
      // The two static links remain available even when offline.
    } finally {
      clearTimeout(timer);
      figures.querySelector('span').hidden = stats.classList.contains('ready');
    }
  }
  display();
})();
