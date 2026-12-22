(() => {
'use strict';
const byId=id=>document.getElementById(id);
const data=JSON.parse(byId('walkthrough-data').content.textContent);
const setText=(id,value)=>{byId(id).textContent=value};
const ar=data.locale==='ar';
const t=(en,arab)=>ar?arab:en;
const svg=document.querySelector('.archive');
const motion=matchMedia('(prefers-reduced-motion: reduce)');
function replay(){
  if(!svg||motion.matches)return;
  svg.classList.remove('playing');
  void svg.getBoundingClientRect();
  svg.classList.add('playing');
}
document.querySelector('[data-replay]')?.addEventListener('click',replay);
motion.addEventListener('change',()=>svg?.classList.remove('playing'));
const fixtureButtons=[...document.querySelectorAll('[data-fixture]')];
function select(index){
  const pass=index===1, mode=pass?'0644':'0666';
  document.body.classList.toggle('passed',pass);
  fixtureButtons.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===index)));
  document.querySelectorAll('[data-log]').forEach((a,i)=>a.hidden=i!==index);
  setText('mode',mode);
  document.querySelector('.bits').replaceChildren(document.createTextNode(pass?'rw-r--r--':'rw-rw-r'));
  if(!pass){
    const mark=document.createElement('mark');
    mark.textContent='w';
    document.querySelector('.bits').append(mark,'-');
  }
  const result=byId('fixture-result');
  result.replaceChildren();
  if(!pass){
    const rule=document.createElement('bdi');
    rule.textContent='R004';
    result.append(rule,' · ');
  }
  result.append(pass?t('Passed · No findings','اجتاز الفحص دون مخالفات'):t('Others can write','يمكن للآخرين الكتابة'));
  document.querySelector('[data-status]').textContent=pass?'0':'4';
  if(svg){
    svg.querySelector('[data-tag]').textContent=pass?'PASS':'R004';
    svg.querySelector('[data-exit]').textContent=pass?'exit 0':'exit 4';
  }
  document.querySelectorAll('[data-bit]').forEach((td,i)=>{
    td.textContent=Number(mode[1+Math.floor(i/3)]) & [4,2,1][i%3]?t('Yes','نعم'):t('No','لا');
    td.classList.toggle('marked',!pass&&i===7);
  });
  setText('bit-explanation',pass?data.modeClear:data.modeSet);
  replay();
}
fixtureButtons.forEach((b,i)=>b.addEventListener('click',()=>select(i)));
select(0);
document.querySelectorAll('[data-copy]').forEach(b=>b.addEventListener('click',async()=>{
  const el=b.previousElementSibling;
  const label=b.dataset.label ||= b.getAttribute('aria-label');
  try{
    await navigator.clipboard.writeText(el.textContent);
    b.classList.add('copied');
    b.setAttribute('aria-label',t('Copied','تم النسخ'));
  }catch{
    const range=document.createRange();range.selectNodeContents(el);
    const sel=getSelection();sel.removeAllRanges();sel.addRange(range);
    b.setAttribute('aria-label',t('Text selected','تم تحديد النص'));
  }
  setTimeout(()=>{b.classList.remove('copied');b.setAttribute('aria-label',label)},1800);
}));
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
      clearPreview(); status(data.deleted);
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
