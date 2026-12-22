(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const data = JSON.parse(byId('game-data').content.textContent);
  const form = byId('round');
  const start = byId('start');
  const practice = byId('practice-round');
  const pause = byId('pause');
  const review = byId('review');
  const number = new Intl.NumberFormat(data.locale);
  const set = (id, text) => { byId(id).textContent = text; };
  let index, score, misses, remaining, deadline, timer;
  let phase = 'idle';
  let timed = true;
  byId('game-controls').hidden = false;

  function choices(name, label, options) {
    const group = document.createElement('fieldset');
    const legend = document.createElement('legend');
    legend.textContent = label;
    group.append(legend);
    options.forEach((option, i) => {
      const row = document.createElement('label');
      const radio = document.createElement('input');
      Object.assign(radio, {type:'radio', name, value:String(i), required:true});
      row.append(radio, document.createTextNode(option));
      group.append(row);
    });
    return group;
  }

  function showCard() {
    const card = data.deck[index];
    set('card-title', card.title);
    set('card-priority', card.priority || '');
    set('card-technical', card.technical || '');
    set('card-excerpt', card.excerpt ? data.evidence + ' · ' + card.excerpt : '');
    set('card-claim', card.claim ? data.claim + ' · ' + card.claim : '');
    const fields = [choices('move', data.move, card.choices)];
    if (!data.archive) fields.push(choices('proof', data.proof, [data.attach, data.unproven]));
    byId('choices').replaceChildren(...fields);
    byId('card-title').focus();
  }

  function finish(expired, feedback = '') {
    clearInterval(timer);
    phase = 'finished';
    form.hidden = true;
    pause.hidden = true;
    start.disabled = practice.disabled = false;
    start.textContent = data.replay;
    const outcome = expired
      ? data.timeUp + ' · ' + data.unresolved + ' ' + number.format(data.deck.length - index) + ' · ' + data.loss
      : score >= data.target ? data.complete : (data.archive ? data.complete + ' · ' : '') + data.loss;
    set('feedback', [feedback, outcome, number.format(score) + ' / ' + number.format(data.maximum)].filter(Boolean).join(' · '));
    for (const missed of misses) {
      const item = document.createElement('li');
      item.textContent = missed;
      review.append(item);
    }
    if (!document.hidden) start.focus();
  }

  function tick() {
    if (!timed || phase !== 'running') return;
    remaining = Math.max(0, deadline - performance.now());
    set('clock', number.format(Math.ceil(remaining / 1000)));
    if (!remaining) finish(true);
  }

  function resume() {
    phase = 'running';
    form.hidden = false;
    pause.textContent = data.pause;
    if (timed) {
      deadline = performance.now() + remaining;
      timer = setInterval(tick, 150);
      tick();
    }
  }

  function pauseRound() {
    tick();
    if (phase !== 'running') return;
    clearInterval(timer);
    phase = 'paused';
    form.hidden = true;
    pause.textContent = data.resume;
    set('feedback', data.paused);
    if (!document.hidden) pause.focus();
  }

  function begin(useTimer) {
    index = score = 0;
    misses = [];
    remaining = data.duration * 1000;
    timed = useTimer;
    set('feedback', '');
    set('points', number.format(0));
    set('clock', timed ? number.format(data.duration) : '—');
    review.replaceChildren();
    start.disabled = practice.disabled = true;
    pause.hidden = false;
    resume();
    showCard();
  }

  start.addEventListener('click', () => begin(true));
  practice.addEventListener('click', () => begin(false));
  pause.addEventListener('click', () => {
    if (phase === 'running') pauseRound();
    else if (phase === 'paused') {
      resume();
      set('feedback', '');
      byId('card-title').focus();
    }
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && phase === 'running') pauseRound();
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    tick();
    if (phase !== 'running') return;
    const card = data.deck[index];
    const selected = new FormData(form);
    const answers = card.correct.map((right,i) => Number(selected.get(i ? 'proof' : 'move')) === right);
    const points = answers.filter(Boolean).length;
    const rightMove = card.choices[card.correct[0]];
    const rightProof = data.archive ? '' : card.correct[1] ? data.unproven : data.attach;
    const explanation = [points === answers.length ? data.correct : data.missed, rightMove, rightProof, card.reason].filter(Boolean).join(' · ');
    if (points !== answers.length) misses.push([card.title, explanation, card.excerpt || card.technical].join(' · '));
    score += points;
    index++;
    set('points', number.format(score));
    if (index === data.deck.length) finish(false, explanation);
    else {
      set('feedback', explanation);
      showCard();
    }
  });
})();
