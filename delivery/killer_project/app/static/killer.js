/*
 * Окно настроек KILLER (/killer, docs/killer.md).
 *
 * По разделу на режим: вкл/выкл, настройки по описанию из
 * GET /api/killer/modes (`schema` — поля рисуются по нему, новая настройка
 * на сервере появляется здесь сама), доступ — группы, проекты парка
 * (GET /api/park) и исключения. Сверху — строка статуса из
 * GET /api/killer/status и стоп-кран.
 *
 * Правки раздела живут черновиком до «сохранить»: опрос статуса обновляет
 * только состояние режима и не затирает то, что человек набрал.
 */
const TOKEN = new URLSearchParams(location.search).get('token') || '';
const q = (p) => p + (p.includes('?') ? '&' : '?') + 'token=' + encodeURIComponent(TOKEN);
const api = (p, o = {}) => fetch(q(p),
  { headers: { 'Content-Type': 'application/json' }, ...o });
const esc = (s) => String(s ?? '').replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const $ = (id) => document.getElementById(id);

const НЕТ_РУЧЕК = 'после перезапуска панели: у этой панели ручек KILLER ещё нет';
const КЛАСС = { 'выкл': '', 'взведён': 'armed', 'работает': 'run', 'резерв': 'reserve' };
const ДОСТУП = ['projects', 'groups', 'exclude'];

let данные = null;          // ответ /api/killer/modes
let проекты = [];           // парк: [{path, name, label}]
const черновик = {};        // mode → {settings, access}
const фильтр = {};          // `${mode}:${поле}` → строка фильтра

$('back').href = '/?token=' + encodeURIComponent(TOKEN);

const копия = (x) => JSON.parse(JSON.stringify(x));
const грязный = (m) => JSON.stringify(черновик[m]) !== JSON.stringify(
  { settings: данные.modes[m].settings, access: данные.modes[m].access });
const имяПроекта = (путь) => {
  const p = проекты.find((x) => x.path.toLowerCase() === путь.toLowerCase());
  return p ? (p.label || p.name) : путь.split(/[\\/]/).pop() || путь;
};

function левое(сек) {
  if (сек == null) return '';
  const ч = Math.floor(сек / 3600), м = Math.floor((сек % 3600) / 60);
  return ч >= 24 ? `${Math.floor(ч / 24)} д ${ч % 24} ч` : `${ч}:${String(м).padStart(2, '0')}`;
}

/* ---------- строка статуса ---------- */

function строка(s) {
  const части = [];
  for (const m of s.order || []) {
    const р = s.modes[m];
    части.push(`${esc(р.short)} <b>${esc(р.state)}</b>`);
  }
  for (const [к, имя] of [['5h', '5ч'], ['7d', '7д']]) {
    const л = s.limits?.[к];
    if (л && typeof л.pct === 'number')
      части.push(`${имя} <b>${Math.round(л.pct)} %</b>` +
        (л.left_sec != null ? ` · сброс ${левое(л.left_sec)}` : ''));
  }
  части.push(`движок: <b>${s.engine ? 'подключён' : (s.engine_mode || 'не подключён')}</b>`);
  $('line').innerHTML = части.map((x) => `<span>${x}</span>`).join('');
  движокСтрока(s);
}

/* ---------- этап B: строка движка ---------- */

function движокСтрока(s) {
  const р = s['решение'];
  if (!('строка' in s)) {
    $('eng').innerHTML = 'движок: <b>после перезапуска панели</b> — у этой панели петли решений ещё нет';
    return;
  }
  $('eng').innerHTML = `движок (${esc(s.engine_mode || 'сухо')}): <b>${esc(s['строка'])}</b>` +
    (р && р['действие'] ? `<br><span class="act">${esc(р['действие'])}</span> — ${esc(р['причина'] || '')}` : '');
}

function состояние(m, р) {
  const el = $(`m-${m}`);
  if (!el) return;
  el.classList.remove('armed', 'run', 'reserve');
  if (КЛАСС[р.state]) el.classList.add(КЛАСС[р.state]);
  el.querySelector('.st b').textContent = р.state;
  const sw = el.querySelector('.sw');
  sw.classList.toggle('on', р.enabled);
  sw.querySelector('input').checked = р.enabled;
  sw.querySelector('.lbl').textContent = р.enabled ? 'вкл' : 'выкл';
  данные.modes[m].enabled = р.enabled;
  данные.modes[m].state = р.state;
}

async function опрос() {
  try {
    const r = await api('/api/killer/status');
    if (!r.ok) { $('line').textContent = НЕТ_РУЧЕК; return; }
    const s = await r.json();
    строка(s);
    if (данные) for (const m of s.order) состояние(m, s.modes[m]);
  } catch {
    $('line').textContent = 'панель не отвечает';
  }
}

/* ---------- поля настроек ---------- */

function поле(m, к, о) {
  const v = черновик[m].settings[к];
  const id = `f-${m}-${к}`;
  const подпись = `<label for="${id}">${esc(о.label || к)}` +
    (о.hint ? `<span class="hint">${esc(о.hint)}</span>` : '') + '</label>';
  let ввод;
  if (о.kind === 'bool') {
    ввод = `<span class="chk"><input type="checkbox" id="${id}" data-k="${к}" ${v ? 'checked' : ''}>` +
      `<span>${v ? 'вкл' : 'выкл'}</span></span>`;
  } else if (о.kind === 'int' || о.kind === 'num') {
    ввод = `<input type="number" id="${id}" data-k="${к}" min="${о.min}" max="${о.max}"` +
      ` step="${о.kind === 'int' ? 1 : 0.5}" value="${esc(v)}">`;
  } else if (о.kind === 'enum') {
    ввод = `<select id="${id}" data-k="${к}">` + о.choices.map(([зн, имя]) =>
      `<option value="${esc(зн)}" ${зн === v ? 'selected' : ''}>${esc(имя)}</option>`).join('') +
      '</select>';
  } else {
    ввод = `<input type="text" id="${id}" data-k="${к}" value="${esc(v)}" spellcheck="false">`;
  }
  return подпись + ввод;
}

/* ---------- доступ ---------- */

function итогДоступа(m) {
  const a = черновик[m].access;
  const пути = new Map();
  for (const p of a.projects) пути.set(p.toLowerCase(), p);
  for (const г of a.groups) {
    const g = данные.groups.find((x) => x.name.toLowerCase() === г.toLowerCase());
    for (const p of g?.members || []) пути.set(p.toLowerCase(), p);
  }
  for (const p of a.exclude) пути.delete(p.toLowerCase());
  return пути.size;
}

function списокВыбора(m, поле) {
  const выбрано = черновик[m].access[поле];
  const есть = new Set(выбрано.map((x) => x.toLowerCase()));
  const ф = (фильтр[`${m}:${поле}`] || '').toLowerCase();
  const все = проекты.map((p) => ({ path: p.path, name: p.label || p.name, gone: false }));
  // Записанное, но пропавшее из парка, остаётся видимым: иначе его нельзя
  // было бы снять.
  for (const p of выбрано)
    if (!все.some((x) => x.path.toLowerCase() === p.toLowerCase()))
      все.push({ path: p, name: p.split(/[\\/]/).pop() || p, gone: true });
  const видно = все
    .filter((p) => !ф || p.name.toLowerCase().includes(ф) || p.path.toLowerCase().includes(ф))
    .sort((a, b) => (есть.has(b.path.toLowerCase()) - есть.has(a.path.toLowerCase()))
      || a.name.localeCompare(b.name, 'ru'));
  if (!видно.length) return '<div class="item"><small>// ничего не найдено</small></div>';
  return видно.map((p) => {
    const on = есть.has(p.path.toLowerCase());
    return `<label class="item ${on ? 'on' : ''} ${p.gone ? 'gone' : ''}" title="${esc(p.path)}">` +
      `<input type="checkbox" data-pick="${поле}" data-path="${esc(p.path)}" ${on ? 'checked' : ''}>` +
      `<span class="nm">${esc(p.name)}</span><small>${p.gone ? 'нет в парке · ' : ''}${esc(p.path)}</small></label>`;
  }).join('');
}

function выбор(m, поле, заголовок, пусто) {
  const n = черновик[m].access[поле].length;
  return `<div class="pick" data-field="${поле}">
    <div class="head"><span>${заголовок}: ${n}</span>
      <input type="search" placeholder="// фильтр" data-filter="${поле}"
             value="${esc(фильтр[`${m}:${поле}`] || '')}"></div>
    <div class="list">${проекты.length || n ? списокВыбора(m, поле)
      : `<div class="item"><small>${пусто}</small></div>`}</div>
  </div>`;
}

function доступ(m) {
  const a = черновик[m].access;
  const группы = данные.groups.length
    ? данные.groups.map((g) => {
      const on = a.groups.some((x) => x.toLowerCase() === g.name.toLowerCase());
      return `<button type="button" class="${on ? 'on' : ''}" data-group="${esc(g.name)}"
        style="--c:${esc(g.color || '#7a7a8a')}" title="проектов в группе: ${g.members.length}">` +
        `<i></i>${esc(g.name)} · ${g.members.length}</button>`;
    }).join('')
    : '<span class="none">// групп нет — их заводят на карте</span>';
  const итог = итогДоступа(m);
  const пуст = !a.projects.length && !a.groups.length;
  return `<div class="access">
    <h3>доступ · итого проектов: <b>${итог}</b>
      ${пуст ? '<span class="warn">· доступ пуст — режим никуда не пойдёт</span>' : ''}</h3>
    <div class="chips">${группы}</div>
    ${выбор(m, 'projects', 'проекты', 'парк не прочитан')}
    ${выбор(m, 'exclude', 'исключения (сильнее групп)', 'парк не прочитан')}
  </div>`;
}

/* ---------- раздел режима ---------- */

function раздел(m) {
  const р = данные.modes[m];
  const схема = данные.schema[m];
  const к = КЛАСС[р.state] || '';
  return `<section class="mode ${к}" id="m-${m}" data-mode="${m}">
    <header>
      <h2>${esc(р.name)}</h2>
      <span class="st"><i></i><b>${esc(р.state)}</b></span>
      <span class="sp"></span>
      <label class="sw ${р.enabled ? 'on' : ''}" title="включить или выключить режим">
        <input type="checkbox" data-toggle ${р.enabled ? 'checked' : ''}>
        <span class="track"><i></i></span><span class="lbl">${р.enabled ? 'вкл' : 'выкл'}</span></label>
    </header>
    <div class="about">${esc(р.about)}</div>
    <div class="fields">${Object.entries(схема).map(([кл, о]) => поле(m, кл, о)).join('')}</div>
    ${доступ(m)}
    <div class="acts">
      <button type="button" class="go" data-save>сохранить</button>
      <button type="button" data-reset>вернуть как было</button>
      <span class="msg"></span>
    </div>
  </section>`;
}

function перерисоватьДоступ(m) {
  const el = $(`m-${m}`);
  const старый = el.querySelector('.access');
  const фокус = el.contains(document.activeElement)
    ? document.activeElement.dataset?.filter : undefined;
  const курсор = document.activeElement?.selectionStart;
  старый.outerHTML = доступ(m);
  if (фокус) {
    const inp = el.querySelector(`[data-filter="${фокус}"]`);
    inp.focus();
    if (курсор != null) inp.setSelectionRange(курсор, курсор);
  }
  отметить(m);
}

function отметить(m, текст, вид) {
  const msg = $(`m-${m}`).querySelector('.msg');
  if (текст != null) {
    msg.textContent = текст;
    msg.className = 'msg ' + (вид || '');
    return;
  }
  if (грязный(m)) { msg.textContent = 'есть несохранённые правки'; msg.className = 'msg dirty'; }
  else if (msg.classList.contains('dirty')) { msg.textContent = ''; msg.className = 'msg'; }
}

function навесить(m) {
  const el = $(`m-${m}`);
  el.addEventListener('change', async (e) => {
    const t = e.target;
    if (t.dataset.toggle !== undefined) return переключить(m, t);
    if (t.dataset.pick) {
      const список = черновик[m].access[t.dataset.pick];
      const путь = t.dataset.path;
      const i = список.findIndex((x) => x.toLowerCase() === путь.toLowerCase());
      if (t.checked && i < 0) список.push(путь);
      if (!t.checked && i >= 0) список.splice(i, 1);
      return перерисоватьДоступ(m);
    }
    const к = t.dataset.k;
    if (!к) return;
    const о = данные.schema[m][к];
    let v;
    if (о.kind === 'bool') { v = t.checked; t.nextElementSibling.textContent = v ? 'вкл' : 'выкл'; }
    else if (о.kind === 'int' || о.kind === 'num') v = t.value === '' ? null : Number(t.value);
    else v = t.value;
    черновик[m].settings[к] = v;
    отметить(m);
  });
  el.addEventListener('input', (e) => {
    const поле = e.target.dataset.filter;
    if (!поле) return;
    фильтр[`${m}:${поле}`] = e.target.value;
    el.querySelector(`.pick[data-field="${поле}"] .list`).innerHTML = списокВыбора(m, поле);
  });
  el.addEventListener('click', async (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.group) {
      const список = черновик[m].access.groups;
      const i = список.findIndex((x) => x.toLowerCase() === b.dataset.group.toLowerCase());
      if (i >= 0) список.splice(i, 1); else список.push(b.dataset.group);
      return перерисоватьДоступ(m);
    }
    if (b.dataset.save !== undefined) return сохранить(m, b);
    if (b.dataset.reset !== undefined) {
      черновик[m] = копия({ settings: данные.modes[m].settings, access: данные.modes[m].access });
      el.outerHTML = раздел(m);
      навесить(m);
      отметить(m, 'возвращено как было', '');
    }
  });
}

async function переключить(m, t) {
  const р = данные.modes[m];
  const хочу = t.checked;
  if (хочу) {
    const трата = m === 'router'
      ? 'Режим будет тратить суточные квоты моделей роутера (не подписку Claude).'
      : 'Режим будет тратить подписку Claude (окно 5 ч и неделю).';
    const пусто = !р.access.projects.length && !р.access.groups.length
      ? '\n\nДоступ пуст (сохранённый) — режим никуда не пойдёт.' : '';
    const движок = данные.engine ? '' : `\n\nДвижок: ${данные['движок']}.`;
    if (!confirm(`Включить ${р.name}?\n\n${р.about}\n\n${трата}${пусто}${движок}`)) {
      t.checked = false;
      return;
    }
  }
  try {
    const r = await api(`/api/killer/modes/${m}`,
      { method: 'POST', body: JSON.stringify({ enabled: хочу }) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { t.checked = !хочу; return отметить(m, `не записано: ${d.detail || r.status}`, 'bad'); }
    состояние(m, d.mode);
    отметить(m, (хочу ? 'включён' : 'выключен') +
      (d['предупреждения']?.length ? ' · ' + d['предупреждения'].join(' · ') : ''),
      d['предупреждения']?.length ? 'bad' : 'ok');
  } catch (e) {
    t.checked = !хочу;
    отметить(m, `панель не ответила: ${e}`, 'bad');
  }
  опрос();
}

async function сохранить(m, b) {
  b.disabled = true;
  try {
    const r = await api(`/api/killer/modes/${m}`,
      { method: 'POST', body: JSON.stringify(черновик[m]) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) return отметить(m, `не сохранено: ${d.detail || r.status}`, 'bad');
    данные.modes[m] = d.mode;
    черновик[m] = копия({ settings: d.mode.settings, access: d.mode.access });
    $(`m-${m}`).outerHTML = раздел(m);
    навесить(m);
    const пр = d['предупреждения'] || [];
    отметить(m, (d.changed ? 'сохранено' : 'без изменений') + (пр.length ? ' · ' + пр.join(' · ') : ''),
      пр.length ? 'bad' : 'ok');
  } catch (e) {
    отметить(m, `панель не ответила: ${e}`, 'bad');
  } finally {
    b.disabled = false;
  }
}

/* ---------- стоп-кран и загрузка ---------- */

$('stop').addEventListener('click', async () => {
  try {
    const r = await api('/api/killer/stop', { method: 'POST' });
    if (!r.ok) { alert(`стоп-кран: ${r.status === 404 ? НЕТ_РУЧЕК : r.status}`); return; }
    const d = await r.json();
    for (const m of Object.keys(d.modes)) if ($(`m-${m}`)) состояние(m, d.modes[m]);
  } catch (e) {
    alert(`стоп-кран: панель не ответила — ${e}`);
  }
  опрос();
});

async function загрузить() {
  let r;
  try { r = await api('/api/killer/modes'); } catch (e) { r = null; }
  if (!r || !r.ok) {
    $('note').className = 'note bad';
    $('note').innerHTML = `<b>Ручек KILLER нет</b> — ${esc(НЕТ_РУЧЕК)}` +
      (r ? ` (ответ ${r.status}).` : '.') +
      ' Страница отдаётся с диска, а ручки подключаются только при запуске панели.';
    $('stop').disabled = true;
    return;
  }
  данные = await r.json();
  try {
    const p = await api('/api/park');
    проекты = p.ok ? ((await p.json()).projects || []) : [];
  } catch { проекты = []; }
  $('note').innerHTML = '<b>Движок:</b> ' +
    (данные.engine ? 'подключён — режимы работают по своим триггерам.'
      : esc(данные['движок']) + '. Кнопки, настройки, лестница и планы хранятся в базе панели;' +
        ' петля решений пишет в журнал (ниже), что сделала бы; выжимщиков поднимет этап C.') +
    ' Доступ меняет только человек здесь; пустой доступ — никуда.' +
    (проекты.length ? '' : ' <b>Парк не прочитан</b> — проекты для доступа не показаны.');
  for (const m of данные.order)
    черновик[m] = копия({ settings: данные.modes[m].settings, access: данные.modes[m].access });
  $('modes').innerHTML = данные.order.map(раздел).join('');
  for (const m of данные.order) навесить(m);
  опрос();
}

/* ---------- этап B: лестница (§4.1) ---------- */

const ЛЕСТНИЦА_ПОЛЯ = ['rank', 'weight', 'mission', 'recipe', 'inexhaustible', 'killer_ok', 'max_sessions'];
let лестница = null;          // строки с сервера
const правкиЛестницы = {};    // путь (строчными) → {поле: значение}

function строкаЛестницы(с, i) {
  const к = с.project_path.toLowerCase();
  const п = правкиЛестницы[к] || {};
  const v = (поле) => (поле in п ? п[поле] : с[поле]);
  const пз = с['поставленные'];
  const авто = пз ? `${пз['свободных_авто']} / ${пз['авто']}` : '—';
  const чис = (поле, шаг, мин, макс) => `<input type="number" data-f="${поле}" step="${шаг}"` +
    ` min="${мин}" max="${макс}" value="${esc(v(поле))}">`;
  const txt = (поле) => `<input type="text" data-f="${поле}" value="${esc(v(поле))}" spellcheck="false">`;
  const chk = (поле) => `<input type="checkbox" data-f="${поле}" ${v(поле) ? 'checked' : ''}>`;
  return `<tr data-path="${esc(с.project_path)}" class="${Object.keys(п).length ? 'dirty' : ''}">
    <td><button type="button" data-up ${i ? '' : 'disabled'} title="выше">↑</button>
        <button type="button" data-down ${i < лестница.length - 1 ? '' : 'disabled'} title="ниже">↓</button></td>
    <td class="nm" title="${esc(с.project_path)} · писал: ${esc(с.updated_by || '—')}">${esc(имяПроекта(с.project_path))}</td>
    <td>${чис('rank', 1, -10000, 10000)}</td><td>${чис('weight', 0.5, 0, 100)}</td>
    <td>${txt('mission')}</td><td>${txt('recipe')}</td>
    <td>${chk('inexhaustible')}</td><td>${chk('killer_ok')}</td>
    <td>${чис('max_sessions', 1, 1, 12)}</td>
    <td title="свободных [авто] / всего [авто] в «поставленных»">${авто}</td>
    <td><button type="button" class="danger" data-del title="убрать из лестницы">✕</button></td></tr>`;
}

function рисоватьЛестницу() {
  if (!лестница) return;
  $('ladder-body').innerHTML = лестница.length
    ? `<table class="grid"><thead><tr><th></th><th>проект</th><th>rank</th><th>вес</th><th>миссия</th>
        <th>рецепт</th><th>неисч.</th><th>killer_ok</th><th>потолок</th><th>[авто]</th><th></th></tr></thead>
        <tbody>${лестница.map(строкаЛестницы).join('')}</tbody></table>`
    : '<span class="none">// лестница пуста — проект без строки вне раздачи, режим туда не пойдёт</span>';
  const есть = new Set(лестница.map((с) => с.project_path.toLowerCase()));
  $('ladder-add').innerHTML = '<option value="">+ проект в лестницу…</option>' + проекты
    .filter((p) => !есть.has(p.path.toLowerCase()))
    .sort((a, b) => (a.label || a.name).localeCompare(b.label || b.name, 'ru'))
    .map((p) => `<option value="${esc(p.path)}">${esc(p.label || p.name)}</option>`).join('');
  const n = Object.keys(правкиЛестницы).length;
  отметитьЛестницу(n ? `несохранённых строк: ${n}` : '', n ? 'dirty' : '');
}

function отметитьЛестницу(текст, вид) {
  $('ladder-msg').textContent = текст;
  $('ladder-msg').className = 'msg ' + (вид || '');
}

async function загрузитьЛестницу() {
  try {
    const r = await api('/api/ladder');
    if (!r.ok) {
      $('ladder-body').innerHTML = `<span class="none">// ${r.status === 404 ? esc(НЕТ_РУЧЕК) : 'ответ ' + r.status}</span>`;
      $('ladder-save').disabled = true;
      return;
    }
    лестница = (await r.json()).rows || [];
    рисоватьЛестницу();
  } catch (e) {
    $('ladder-body').innerHTML = `<span class="none">// панель не ответила: ${esc(e)}</span>`;
  }
}

async function записатьЛестницу(rows, что) {
  try {
    const r = await api('/api/ladder', { method: 'PUT', body: JSON.stringify({ rows }) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) return отметитьЛестницу(`не записано: ${d.detail || r.status}`, 'bad'), false;
    лестница = d.rows || [];
    for (const row of rows) delete правкиЛестницы[String(row.project).toLowerCase()];
    рисоватьЛестницу();
    отметитьЛестницу(`${что}: изменено строк ${d.changed}`, 'ok');
    return true;
  } catch (e) {
    отметитьЛестницу(`панель не ответила: ${e}`, 'bad');
    return false;
  }
}

$('ladder-body').addEventListener('change', (e) => {
  const t = e.target;
  const tr = t.closest('tr');
  if (!tr || !t.dataset.f) return;
  const к = tr.dataset.path.toLowerCase();
  const с = лестница.find((x) => x.project_path.toLowerCase() === к);
  let v = t.type === 'checkbox' ? t.checked : t.type === 'number' ? Number(t.value) : t.value;
  if (t.type === 'number' && (t.value === '' || Number.isNaN(v))) v = с[t.dataset.f];
  правкиЛестницы[к] = правкиЛестницы[к] || {};
  if (v === с[t.dataset.f]) delete правкиЛестницы[к][t.dataset.f];
  else правкиЛестницы[к][t.dataset.f] = v;
  if (!Object.keys(правкиЛестницы[к]).length) delete правкиЛестницы[к];
  tr.classList.toggle('dirty', !!правкиЛестницы[к]);
  const n = Object.keys(правкиЛестницы).length;
  отметитьЛестницу(n ? `несохранённых строк: ${n}` : '', n ? 'dirty' : '');
});

$('ladder-body').addEventListener('click', async (e) => {
  const b = e.target.closest('button');
  const tr = b && b.closest('tr');
  if (!tr) return;
  const путь = tr.dataset.path;
  const i = лестница.findIndex((x) => x.project_path === путь);
  if (b.dataset.del !== undefined) {
    if (!confirm(`Убрать ${имяПроекта(путь)} из лестницы? Режимы туда больше не пойдут.`)) return;
    return записатьЛестницу([{ project: путь, delete: true }], 'убрана');
  }
  // Порядок — обмен rank с соседом: две строки одним запросом. Равные rank
  // сначала разводятся, иначе обмен ничего бы не поменял.
  const j = b.dataset.up !== undefined ? i - 1 : b.dataset.down !== undefined ? i + 1 : -1;
  if (j < 0 || j >= лестница.length) return;
  const a = лестница[i], c = лестница[j];
  let ra = c.rank, rc = a.rank;
  if (ra === rc) { ra = j < i ? c.rank - 1 : c.rank + 1; rc = c.rank; }
  записатьЛестницу([{ project: a.project_path, rank: ra }, { project: c.project_path, rank: rc }], 'порядок');
});

$('ladder-save').addEventListener('click', () => {
  const rows = Object.entries(правкиЛестницы).map(([к, п]) => ({
    project: лестница.find((x) => x.project_path.toLowerCase() === к).project_path, ...п }));
  if (!rows.length) return отметитьЛестницу('нечего сохранять', '');
  записатьЛестницу(rows, 'сохранено');
});

$('ladder-add').addEventListener('change', (e) => {
  const путь = e.target.value;
  if (путь) записатьЛестницу([{ project: путь }], 'добавлен');
});

/* ---------- этап B: планы окна и журнал ---------- */

const часы = (t) => t ? new Date(t * 1000).toLocaleString('ru-RU',
  { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '—';

async function загрузитьПланы() {
  try {
    const r = await api('/api/killer/plan');
    if (!r.ok) {
      $('plans-body').innerHTML = `<span class="none">// ${r.status === 404 ? esc(НЕТ_РУЧЕК) : 'ответ ' + r.status}</span>`;
      return;
    }
    const d = await r.json();
    $('plans-body').innerHTML = ['killer', 'queen', 'all'].map((m) => {
      const п = d['действующие']?.[m];
      const доступ = d['доступ']?.[m] || [];
      const имя = данные?.modes?.[m]?.name || m;
      const дост = `доступ: ${доступ.length ? доступ.map(имяПроекта).map(esc).join(', ') : 'пуст — никуда'}`;
      if (!п) return `<div class="plan"><b>${esc(имя)}</b>: плана нет — резерв панели · ${дост}</div>`;
      const тело = п.body || {};
      return `<div class="plan"><b>${esc(имя)}</b>: план №${п.id} от ${esc(п.by || '?')}, годен до ${часы(п.valid_until)}` +
        (тело.target_pct != null ? `, цель ${тело.target_pct} %` : '') + ` · ${дост}<ul>` +
        (тело.items || []).map((x) => `<li>${esc(имяПроекта(x.project))} ×${x.sessions}` +
          (x.model ? ` (${esc(x.model)})` : '') + ` — ${esc(x.task || '')}</li>`).join('') + '</ul></div>';
    }).join('');
  } catch (e) {
    $('plans-body').innerHTML = `<span class="none">// панель не ответила: ${esc(e)}</span>`;
  }
}

async function загрузитьЖурнал() {
  const п = new URLSearchParams({ limit: '100' });
  if ($('j-mode').value) п.set('mode', $('j-mode').value);
  if ($('j-actor').value) п.set('actor', $('j-actor').value);
  try {
    const r = await api('/api/killer/journal?' + п.toString());
    if (!r.ok) {
      $('journal-body').innerHTML = `<span class="none">// ${r.status === 404 ? esc(НЕТ_РУЧЕК) : 'ответ ' + r.status}</span>`;
      return;
    }
    const rows = (await r.json()).rows || [];
    $('journal-body').innerHTML = rows.length
      ? `<table class="grid"><thead><tr><th>когда</th><th>кто</th><th>режим</th><th>действие</th><th>почему</th></tr></thead><tbody>` +
        rows.map((з) => `<tr title="${esc(JSON.stringify(з.numbers || {}))}"><td>${часы(з.at)}</td>` +
          `<td>${esc(з.actor)}</td><td>${esc(з.mode || '—')}</td><td class="nm">${esc(з.action)}</td>` +
          `<td>${esc(з.reason || '')}</td></tr>`).join('') + '</tbody></table>'
      : '<span class="none">// записей нет</span>';
  } catch (e) {
    $('journal-body').innerHTML = `<span class="none">// панель не ответила: ${esc(e)}</span>`;
  }
}

$('j-mode').addEventListener('change', загрузитьЖурнал);
$('j-actor').addEventListener('change', загрузитьЖурнал);

загрузить().then(() => { загрузитьЛестницу(); загрузитьПланы(); загрузитьЖурнал(); });
setInterval(опрос, 5000);
setInterval(() => { загрузитьПланы(); загрузитьЖурнал(); }, 15000);
