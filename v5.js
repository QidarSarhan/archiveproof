(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const data = JSON.parse(byId('walkthrough-data').textContent);
  const setText = (id, value) => { byId(id).textContent = value; };
  document.querySelectorAll('[data-js]').forEach(element => { element.hidden = false; });

  if (data.archive) {
    const buttons = [...document.querySelectorAll('[data-fixture]')];
    const bits = [...document.querySelectorAll('[data-bit]')];
    buttons.forEach((button, index) => button.addEventListener('click', () => {
      const fixture = data.fixtures[index];
      setText('mode', fixture.mode);
      setText('fixture-result', fixture.finding);
      byId('fixture-result').toggleAttribute('data-pass', index === 1);
      buttons.forEach((item, i) => item.setAttribute('aria-pressed', String(i === index)));
      [...fixture.mode.slice(-3)].forEach((digit, row) => {
        [4, 2, 1].forEach((mask, col) => {
          bits[row * 3 + col].textContent = Number(digit) & mask ? data.yes : data.no;
        });
      });
      bits[7].classList.toggle('marked', index === 0);
      setText('bit-explanation', index === 0 ? data.bitOn : data.bitOff);
    }));
  } else {
    byId('show-plan').addEventListener('click', () => {
      const sourced = byId('scenario').value === '0';
      const status = sourced ? 'SOURCED' : 'UNPROVEN';
      setText('ledger-state', status);
      setText('ledger-source', sourced ? data.ledgerYes : data.ledgerNo);
      byId('ledger').open = true;
      setText('plan-status', data.planStatus + status);
    });
  }

  const scene = document.querySelector('[data-scene]');
  if (scene) {
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    const replay = scene.querySelector('[data-replay]');
    let visible = false;
    let played = false;
    const settle = () => scene.classList.remove('playing');
    const play = () => {
      settle();
      if (reduced.matches || document.hidden || !visible) return;
      void scene.offsetWidth;
      scene.classList.add('playing');
      played = true;
    };
    replay.addEventListener('click', play);
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) settle();
    });
    reduced.addEventListener('change', settle);
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(([entry]) => {
        visible = entry.isIntersecting;
        if (!visible) settle();
        if (visible && !played && scene.hasAttribute('data-autoplay')) play();
      }).observe(scene);
      replay.hidden = false;
    }
  }

  const checks = [...document.querySelectorAll('[data-check]')];
  const storageKey = data.product + ':checklist:' + data.locale;
  const status = message => setText('worksheet-status', message);
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey));
    if (Array.isArray(saved)) {
      checks.forEach((check, i) => { check.checked = saved[i] === true; });
      status(data.restored);
    }
  } catch { status(data.unavailable); }
  byId('save-checks').addEventListener('click', () => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(checks.map(check => check.checked)));
      status(data.saved);
    } catch { status(data.unavailable); }
  });
  byId('delete-checks').addEventListener('click', () => {
    try {
      localStorage.removeItem(storageKey);
      checks.forEach(check => { check.checked = false; });
      status(data.deleted);
    } catch { status(data.unavailable); }
  });
  const preview = byId('card-preview');
  const download = byId('download-card');
  const practice = byId('practice');
  const clearPreview = () => {
    preview.textContent = '';
    preview.hidden = true;
    download.hidden = true;
  };
  practice.addEventListener('input', clearPreview);
  practice.addEventListener('reset', clearPreview);
  checks.forEach(check => check.addEventListener('change', clearPreview));
  practice.addEventListener('submit', event => {
    event.preventDefault();
    const values = [...practice.querySelectorAll('[data-field]')].map(input => input.value.trim());
    const lines = [data.practice, ...data.labels.map((label, i) => values[i] ? label + ' — ' + values[i] : '').filter(Boolean)];
    if (data.archive && values[1]) lines.push(Number(values[1].slice(-1)) & 2 ? data.modeSet : data.modeClear);
    lines.push('', ...data.checks.map((label,i) => (checks[i].checked ? '[x] ' : '[ ] ') + label));
    preview.textContent = lines.join('\n');
    preview.hidden = false;
    download.hidden = false;
    status(data.ready);
  });
  download.addEventListener('click', () => {
    const url = URL.createObjectURL(new Blob([preview.textContent], {type:'text/plain;charset=utf-8'}));
    const link = document.createElement('a');
    link.href = url;
    link.download = data.product + '-practice.txt';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
})();
