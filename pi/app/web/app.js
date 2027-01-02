import {connect} from './backend.js';
import {Target} from './target.js';

const $ = id => document.getElementById(id), page = $('page');
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const mm = v => v == null ? '–' : v.toFixed(1) + ' mm';
const time = t => new Date(t).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
// Orange is the project's colour and is never a shooter's (ATRQ-UEX20)
const COLOURS = ['#FFE14D', '#5CC8FF', '#FF9BD0', '#7BE08A', '#C9A6FF', '#E6E6E6', '#FF7A6B', '#4FD9C8'];
let backend, info, poll;

const say = (text, error) => { $('message').textContent = text; $('message').hidden = !text; $('message').className = error ? 'error' : ''; };
async function call(method, url, body) {
  try { const r = await backend.call(method, url, body); say(''); return r; }
  catch (e) { say(e.message, true); throw e; }
}
// Runs fn on a tap, with the button off until it is done. call() shows errors.
const on = (el, fn) => { el.onclick = async () => { el.disabled = true; try { await fn(); } catch (e) { console.warn(e.message); } finally { el.disabled = false; } }; };

const TABS = {Live: live, Results: results, Shooters: shooters, Dev: dev};
function open(name, ...args) {
  clearInterval(poll);
  for (const b of $('tabs').children) b.toggleAttribute('aria-current', b.textContent === name);
  page.innerHTML = ''; say(''); scrollTo(0, 0);
  TABS[name](...args).catch(e => say(e.message, true));
}

// --- one session: target, last shot, figures, shooters and shots

const badge = c => `<span class="badge" style="background:${c[0]}">${esc(c[1])}</span>`;

function sessionPage(isLive) {
  page.innerHTML = `<h1></h1><div id="target"></div><div class="card last" id="chosen" aria-live="polite"></div>
    <div class="row" id="actions"></div><div class="card figures" id="figures"></div>
    <h2>Shooters</h2><div class="card list" id="who"></div><div id="more"></div>
    <h2>Shots, newest first</h2><div class="card list" id="shots"></div>
    <h2>Session</h2><form class="card" id="edit"></form>`;
  let data, selected = null;
  const target = new Target($('target'), id => { selected = id; draw(); });

  function update(d) {
    const last = d.shots.at(-1)?.id, isNew = data && last !== data.shots.at(-1)?.id;
    const other = !data || data.session.id !== d.session.id;
    data = d;
    if (other || isNew) selected = last ?? null;
    if (isNew && isLive) target.whole();      // ATRQ-UEX19
    draw();
    if (other) form();
  }

  function draw() {
    const {session, event, shots, stats} = data, several = data.shooters.length > 1;
    const colours = Object.fromEntries(data.shooters.map((p, i) => [p.id, [COLOURS[i], [...p.name][0].toUpperCase()]]));
    const name = Object.fromEntries(data.shooters.map(p => [p.id, p.name]));
    target.show({shots, colours: several ? colours : null, mask: session.mask_mm, selected});
    page.querySelector('h1').innerHTML = `${esc(event.name)}<small>Session ${data.number}${session.round ? ', ' + esc(session.round) : ''}</small>`;
    const n = shots.findIndex(s => s.id === selected), s = shots[n];
    const way = (v, a, b) => mm(Math.abs(v)) + (v < 0 ? b : a);
    $('chosen').innerHTML = s ? `<div>${esc(name[s.shooter_id])}, shot ${n + 1}<strong>${mm(s.distance)}</strong>from centre</div>
      <div>${way(s.x, ' right', ' left')}\n${way(s.y, ' high', ' low')}${s.uncertain ? '\nUncertain' : ''}</div>` : '<div>No shots yet</div>';
    $('figures').innerHTML = `<div><b>${stats.count}</b>shots</div><div><b>${mm(stats.mean_distance)}</b>mean distance</div><div><b>${mm(stats.group_size)}</b>group size</div>`;
    $('who').innerHTML = data.shooters.map(p => {
      const text = `${several ? badge(colours[p.id]) : ''}<span class="grow">${esc(p.name)}${isLive && several && p.id === session.active_shooter_id ? ' <small>shoots next</small>' : ''}</span>
        <span>${p.stats.count} <small>shots</small> ${mm(p.stats.mean_distance)}</span>`;
      return isLive && several ? `<button data-id="${p.id}" aria-pressed="${p.id === session.active_shooter_id}">${text}</button>` : `<div>${text}</div>`;
    }).join('');
    $('shots').innerHTML = shots.map((s, i) => `<button data-id="${s.id}" aria-pressed="${s.id === selected}">${several ? badge(colours[s.shooter_id]) : ''}
      <span class="grow">${i + 1} <small>${time(s.time)}${s.uncertain ? ', uncertain' : ''}</small></span><span>${mm(s.distance)}</span></button>`).reverse().join('') || '<div>No shots yet</div>';
  }

  $('shots').onclick = e => { const b = e.target.closest('button'); if (b) { selected = +b.dataset.id; draw(); } };
  $('who').onclick = e => {
    const b = e.target.closest('button');
    if (b) call('PUT', `/api/sessions/${data.session.id}/shooters/${b.dataset.id}`, {}).then(update, () => {});
  };

  function form() {
    const s = data.session, field = (k, label, number) => `<label>${label}<input id="f-${k}" name="${k}" ${number ? 'inputmode="decimal"' : ''} value="${esc(s[k])}"></label>`;
    $('edit').innerHTML = `<div class="row">${field('mask_mm', 'Bullseye, mm', 1)}${field('distance_m', 'Distance, m', 1)}</div>
      <div class="row">${field('weapon', 'Rifle')}${field('pellet', 'Pellet')}</div>${field('round', 'Round')}${field('notes', 'Notes')}<button>Save</button>`;
  }
  $('edit').onsubmit = e => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target));
    for (const k of ['mask_mm', 'distance_m']) body[k] = body[k].replace(',', '.');
    call('PATCH', `/api/sessions/${data.session.id}`, body).then(d => { update(d); say('Saved'); }, () => {});
  };
  return {update, target, session: () => data.session};
}

async function live() {
  const view = sessionPage(true);
  $('actions').innerHTML = `${info.dev ? '<button class="main" id="fire">Fire a shot</button>' : ''}<button id="next">New session</button>`;
  if (info.dev) on($('fire'), async () => view.update(await call('POST', '/api/dev/shot', {})));
  on($('next'), async () => view.update(await call('POST', '/api/sessions', {})));
  $('more').innerHTML = '<button id="join">Add a shooter</button><div class="card list" id="choose" hidden></div>';
  on($('join'), async () => {
    const inside = new Set((await call('GET', '/api/live')).shooters.map(p => p.id));
    const free = (await call('GET', '/api/shooters')).filter(p => !inside.has(p.id));
    $('choose').hidden = !$('choose').hidden;
    $('choose').innerHTML = free.map(p => `<button data-id="${p.id}">${esc(p.name)}</button>`).join('') + '<button data-id="">New shooter…</button>';
  });
  $('choose').onclick = async e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (!b.dataset.id) return open('Shooters');
    try { view.update(await call('PUT', `/api/sessions/${view.session().id}/shooters/${b.dataset.id}`, {})); $('choose').hidden = true; } catch {}
  };
  view.update(await call('GET', '/api/live'));
  // With a real server, shots also come from the box and from other devices
  if (backend.shared) poll = setInterval(() => backend.call('GET', '/api/live').then(view.update, () => say('No contact with the target', true)), 700);
}

async function results(sessionId) {
  if (sessionId) {
    const view = sessionPage(false);
    $('actions').innerHTML = '<button id="back">All sessions</button><button id="group">Zoom to group</button>';
    $('back').onclick = () => open('Results');
    $('group').onclick = () => view.target.toGroup();
    return view.update(await call('GET', `/api/sessions/${sessionId}`));
  }
  const events = await call('GET', '/api/events');
  page.innerHTML = '<h1>Results</h1><button id="event">Start a new event</button>' + events.map(e => `<h2>${esc(e.name)}</h2><div class="card list">` +
    e.sessions.map((s, i) => `<button data-id="${s.id}"><span class="grow">Session ${i + 1}${s.round ? ', ' + esc(s.round) : ''} <small>${time(s.started)}<br>${esc(s.shooters)}</small></span><span>${s.shots} <small>shots</small></span></button>`).join('') + '</div>').join('');
  page.onclick = e => { const b = e.target.closest('.list button[data-id]'); if (b && $('event')) open('Results', +b.dataset.id); };
  on($('event'), async () => { await call('POST', '/api/events', {}); open('Live'); });
}

async function shooters() {
  const draw = async () => {
    const all = await call('GET', '/api/shooters');
    page.innerHTML = `<h1>Shooters</h1><div class="card list">${all.map(p => `<button data-id="${p.id}"><span class="grow">${esc(p.name)} <small>${esc(p.birth_year)}</small></span><span>${p.shots} <small>shots</small></span></button>`).join('')}</div>
      <h2 id="title">New shooter</h2><form class="card" id="form"><label>Name<input id="name" name="name" required maxlength="40" autocomplete="off"></label>
      <label>Birth year (optional)<input id="birth" name="birth_year" inputmode="numeric" autocomplete="off"></label><button class="main">Save</button></form>`;
    let id = null;
    page.querySelector('.list').onclick = e => {
      const b = e.target.closest('button');
      if (!b) return;
      const p = all.find(p => p.id === +b.dataset.id);
      id = p.id; $('title').textContent = 'Change ' + p.name; $('name').value = p.name; $('birth').value = p.birth_year ?? ''; $('name').focus();
    };
    $('form').onsubmit = e => {
      e.preventDefault();
      call(id ? 'PATCH' : 'POST', '/api/shooters' + (id ? '/' + id : ''), Object.fromEntries(new FormData(e.target))).then(draw, () => {});
    };
  };
  await draw();
}

async function dev() {
  const tables = await call('GET', '/api/dev/tables');
  page.innerHTML = `<h1>Development<small>App ${esc(info.version)}, database schema ${info.schema}, ${backend.shared ? 'on a server' : backend.saved ? 'saved on this device' : 'not saved: this browser refuses storage'}</small></h1>
    <div class="row"><button id="ten">Fire 10 shots</button><button id="save" hidden>Download database</button></div>
    <h2>Query</h2><form class="card" id="query"><textarea id="sql" aria-label="SQL" autocapitalize="off" autocomplete="off" spellcheck="false">SELECT p.name, COUNT(*) shots, ROUND(AVG(x), 1) x, ROUND(AVG(y), 1) y
FROM shot JOIN shooter p ON p.id = shooter_id GROUP BY p.id</textarea><button class="main">Run</button><div class="scroll" id="answer"></div></form>
    <h2>Tables</h2><div class="card">${tables.map(t => `<details><summary>${esc(t.name)}, ${t.rows} rows</summary><pre>${esc(t.sql)}</pre></details>`).join('')}</div>
    <h2>Start again</h2><button id="reset">Delete all data…</button>`;
  on($('ten'), async () => { for (let i = 0; i < 10; i++) await call('POST', '/api/dev/shot', {}); open('Live'); });
  $('query').onsubmit = async e => {
    e.preventDefault();
    try {
      const r = await call('POST', '/api/dev/sql', {sql: $('sql').value});
      $('answer').innerHTML = `<table><tr>${r.columns.map(c => `<th>${esc(c)}</th>`).join('')}</tr>${r.rows.map(row => `<tr>${row.map(v => `<td>${esc(v)}</td>`).join('')}</tr>`).join('')}</table>`;
    } catch (err) { $('answer').innerHTML = `<p class="error">${esc(err.message)}</p>`; }
  };
  let sure = false;
  on($('reset'), async () => {
    if (!sure) { sure = true; $('reset').textContent = 'Tap again to delete all shots and shooters'; return; }
    await call('POST', '/api/dev/reset', {}); open('Live');
  });
  const downloads = backend.database && await window.claude?.use('downloads');
  if (downloads && $('save')) {
    $('save').hidden = false;
    on($('save'), () => downloads.save({filename: 'airgun.db', data: new Blob([backend.database()])}));
  }
}

try {
  backend = await connect(say);
  info = await backend.call('GET', '/api/info');
  if (!info.dev) delete TABS.Dev;
  $('tabs').innerHTML = Object.keys(TABS).map(t => `<button>${t}</button>`).join('');
  $('tabs').onclick = e => { const b = e.target.closest('button'); if (b) open(b.textContent); };
  open('Live');
} catch (e) { console.error(e); say('Could not start: ' + e.message, true); }
