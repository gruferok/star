/*
 * Окна «факты» и «расход» — общие для панели на ПК и пульта на телефоне.
 *
 * Панель подключает модуль из `index.html`, телефон — из своей оболочки
 * `facts-shell.html`, беря файл с ПК по трубе, как граф. Одна копия кода: две
 * разошлись бы ровно так, как разошлись бы два графа.
 *
 * Окружение подаёт тот, кто подключает (`настроить`): как ходить в ручки
 * (`api`), как экранировать (`esc`), как нарисовать окно (`paint`) и пустоту
 * (`nothing`). На ПК это функции панели, на телефоне — свои, короткие.
 */
let api, esc, paint, nothing;

/*
 * Имена в строках — `.fx-nm`, не `.nm`: на ПК `.nm` — глобальное правило
 * бокового списка офисов (Bebas 16px), и имена папок и файлов проводника
 * выходили заглавной витриной. Все классы модуля — с приставкой fx-.
 *
 * Боковые поля — только на ПК: там окно рисуется прямо в `.p-body`, у
 * которой своих полей нет (строки панели `.row` задают их себе сами), и
 * плитки упирались в край. На телефоне поля даёт тело оболочки
 * (`facts-shell.html`), и второй отступ съел бы ширину узкого экрана.
 */
const CSS = `
  .p-body > .fx-page { padding:2px 15px 0; }
  .p-body > .fx-page .empty { padding-left:0; padding-right:0; }
  .fx-tiles { display:grid; grid-template-columns:repeat(auto-fill,minmax(150px,1fr)); gap:8px; margin:8px 0 14px; }
  .fx-tile { background:#101014; border:1px solid #1e1e28; padding:8px 10px; }
  .fx-tile b { display:block; font-family:'Bebas Neue',Impact,sans-serif; font-size:24px; color:#f5f0f0; letter-spacing:.5px; }
  .fx-tile span { font-family:var(--mono); font-size:10px; color:#7a7a8a; text-transform:uppercase; }
  .fx-h { font-family:var(--mono); font-size:10px; color:#7a7a8a; text-transform:uppercase; margin:16px 0 6px; letter-spacing:1px; }
  .fx-row { display:grid; grid-template-columns:1fr 110px 80px 110px; gap:8px; align-items:center;
            font-family:var(--mono); font-size:11px; padding:3px 4px; border-bottom:1px solid #16161c; }
  .fx-row .fx-nm { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .fx-row .r { text-align:right; color:#7a7a8a; }
  .fx-row.dir .fx-nm { cursor:pointer; color:#f5f0f0; }
  .fx-row.dir .fx-nm:hover { color:#ff3d7f; }
  .fx-heat { height:8px; background:rgba(255,255,255,.05); position:relative; }
  .fx-heat i { position:absolute; left:0; top:0; bottom:0; }
  .fx-bar { display:grid; grid-template-columns:140px 1fr 150px; gap:8px; align-items:center;
            font-family:var(--mono); font-size:11px; padding:2px 0; }
  .fx-bar > span:first-child { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .fx-bar .track { height:8px; background:rgba(255,255,255,.05); }
  .fx-bar .track i { display:block; height:100%; }
  .fx-chart-ctl { display:flex; gap:6px; align-items:center; flex-wrap:wrap; margin:6px 0; font-family:var(--mono); font-size:11px; }
  .fx-chart-ctl button.on { color:#ff3d7f; border-color:#ff3d7f; }
  #fx-chart { width:100%; height:220px; display:block; background:#0a0a0e; border:1px solid #1e1e28; cursor:zoom-in; }
  #fx-tip { font-family:var(--mono); font-size:11px; color:#7a7a8a; min-height:16px; margin-top:4px; }
`;

export function настроить(окружение) {
  ({ api, esc, paint, nothing } = окружение);
  if (!document.getElementById('fx-style')) {
    const st = document.createElement('style');
    st.id = 'fx-style';
    st.textContent = CSS;
    document.head.appendChild(st);
  }
}

/* ---------- факты о папке и тепловая карта ---------- */

const fxSize = n => n == null ? '—' : n >= 1e9 ? (n / 1e9).toFixed(2) + ' ГБ'
  : n >= 1e6 ? (n / 1e6).toFixed(1) + ' МБ' : n >= 1e3 ? Math.round(n / 1e3) + ' КБ' : n + ' Б';
const fxTok = n => n >= 1e9 ? (n / 1e9).toFixed(2) + ' млрд' : n >= 1e6 ? (n / 1e6).toFixed(1) + ' млн'
  : n >= 1e3 ? Math.round(n / 1e3) + ' тыс' : String(n || 0);
const fxUsd = n => '$' + ((n || 0) >= 100 ? Math.round(n).toLocaleString('ru-RU') : (n || 0).toFixed(2));
function fxAgo(t) {
  if (!t) return '—';
  const s = Date.now() / 1000 - t;
  return s < 90 ? 'только что' : s < 3600 ? Math.round(s / 60) + ' мин'
    : s < 86400 ? Math.round(s / 3600) + ' ч' : Math.round(s / 86400) + ' дн';
}
/*
 * Цвет тепла. Тепло = чтения + 3 × правки (по вызовам инструментов в
 * транскриптах). Шкала логарифмическая: горячий файл трогают сотни раз, а
 * тёплый — единицы, и в линейной шкале всё, кроме первого, было бы синим.
 * Ни одного касания — холодное: синий, тем глубже, чем дольше не правили.
 */
function fxHeat(h, top, mtime) {
  const score = (h?.[0] || 0) + 3 * (h?.[1] || 0);
  if (!score) {
    const days = mtime ? (Date.now() / 1000 - mtime) / 86400 : 999;
    return { w: 0, col: days > 30 ? '#1e3a8a' : '#2563eb', score };
  }
  const k = Math.min(1, Math.log(1 + score) / Math.log(1 + Math.max(top, 1)));
  const col = k > 0.75 ? '#f43f5e' : k > 0.5 ? '#f97316' : k > 0.25 ? '#eab308' : '#84cc16';
  return { w: Math.max(4, k * 100), col, score };
}
function fxTile(v, label) { return `<div class="fx-tile"><b>${esc(v)}</b><span>${esc(label)}</span></div>`; }

export async function openFacts(cell, name) {
  paint({ kick: 'факты о проекте', title: name, sub: 'загружаю…', wide: true, html: '' });
  const r = await api('/api/facts?path=' + encodeURIComponent(cell.path));
  if (!r.ok) return paint({ kick: 'факты о проекте', title: name, wide: true,
    sub: 'не прочитано', html: nothing('панель не знает этот проект', cell.path) });
  const d = await r.json();
  const f = d.папка;
  if (!f) return paint({ kick: 'факты о проекте', title: name, wide: true,
    sub: 'обходчик ещё не дошёл до этого проекта',
    html: '<div class="empty note">// Папку обходит отдельный процесс, по кругу: работающие проекты первыми. Загляни через минуту.</div>' });
  const top = (d.горячие[0] ? d.горячие[0][1] + 3 * d.горячие[0][2] : 1);
  const типы = f.типы || [], maxT = Math.max(1, ...типы.map(t => t[2]));
  let html = `<div class="fx-tiles">
      ${fxTile(fxSize(f.байт) + (f.неполный ? '+' : ''), 'вес папки')}
      ${fxTile((f.файлов || 0).toLocaleString('ru-RU'), 'файлов')}
      ${fxTile((f.папок || 0).toLocaleString('ru-RU'), 'папок')}
      ${fxTile(fxAgo(f.последняя_правка), 'последняя правка')}
      ${fxTile(f.за_сутки || 0, 'файлов изменено за сутки*')}
      ${fxTile(f.тёплых_путей || 0, 'путей трогали за 7 дней')}
      ${fxTile((f.касаний || 0).toLocaleString('ru-RU'), 'касаний моделей всего')}
      ${fxTile(f.файлов ? fxSize(f.байт / f.файлов) : '—', 'средний файл')}
    </div>`
    + (f.неполный ? '<div class="empty note">// Папка большая: обход остановлен на пределе, вес — оценка снизу.</div>' : '')
    + `<div class="fx-h">проводник · тепло: чтения + 3×правки моделей · синие — холодные</div>
       <div id="fx-tree"></div>
       <div class="fx-h">горячие пути</div>`
    + (d.горячие.length ? d.горячие.map(h => {
        const t = fxHeat([h[1], h[2]], top);
        return `<div class="fx-row"><span class="fx-nm" title="${esc(h[0])}">${esc(h[0])}</span>
          <span class="r">${h[1]} чт · ${h[2]} пр</span><span class="fx-heat"><i style="width:${t.w}%;background:${t.col}"></i></span>
          <span class="r">${fxAgo(h[3])} назад</span></div>`; }).join('')
      : '<div class="empty note">// Модели ещё ничего здесь не читали и не правили.</div>')
    + `<div class="fx-h">типы файлов по весу</div>`
    + типы.map(t => `<div class="fx-bar"><span>${esc(t[0])} · ${t[1]}</span>
        <span class="track"><i style="width:${t[2] / maxT * 100}%;background:#94a3b8"></i></span>
        <span style="text-align:right">${fxSize(t[2])}</span></div>`).join('')
    + `<div class="fx-h">самые крупные файлы</div>`
    + (f.крупные || []).map(x => `<div class="fx-row"><span class="fx-nm" title="${esc(x[0])}">${esc(x[0])}</span>
        <span class="r">${fxSize(x[1])}</span><span></span><span></span></div>`).join('')
    + `<div class="fx-h">последние изменения</div>`
    + (f.свежие || []).slice(0, 25).map(x => `<div class="fx-row"><span class="fx-nm" title="${esc(x[0])}">${esc(x[0])}</span>
        <span class="r">${fxSize(x[2])}</span><span></span><span class="r">${fxAgo(x[1])} назад</span></div>`).join('')
    + `<div class="empty note">// * по последним 60 изменённым файлам. Обход папки — раз в 30 минут
        (снят ${fxAgo(f.снято)} назад), тепло — по транскриптам всех сессий проекта.</div>`;
  paint({ kick: 'факты о проекте', title: name, wide: true,
    sub: `${fxSize(f.байт)} · ${(f.файлов || 0).toLocaleString('ru-RU')} файлов`,
    html: `<div class="fx-page">${html}</div>` });
  fxTree(cell.path, '', document.getElementById('fx-tree'), 0, top);
}

async function fxTree(path, dir, host, depth, top) {
  host.innerHTML = '<div class="empty note">// читаю папку…</div>';
  const r = await api('/api/facts/tree?path=' + encodeURIComponent(path) + '&dir=' + encodeURIComponent(dir));
  if (!r.ok) { host.innerHTML = '<div class="empty note">// папка не читается</div>'; return; }
  const d = await r.json();
  host.innerHTML = '';
  const pad = depth * 14;
  const row = (it, isDir) => {
    const t = fxHeat(it.тепло, top, it.правка);
    const el = document.createElement('div');
    el.innerHTML = `<div class="fx-row${isDir ? ' dir' : ''}">
        <span class="fx-nm" style="padding-left:${pad}px" title="${esc(it.путь)}">${isDir ? '▸ ' : '· '}${esc(it.имя)}</span>
        <span class="r">${fxSize(it.байт)}${isDir && it.файлов != null ? ' · ' + it.файлов : ''}</span>
        <span class="fx-heat" title="${it.тепло[0]} чтений · ${it.тепло[1]} правок"><i style="width:${t.score ? t.w : 100}%;background:${t.col};opacity:${t.score ? 1 : 0.35}"></i></span>
        <span class="r">${t.score ? 'тронут ' + fxAgo(it.тепло[2]) : 'правка ' + fxAgo(it.правка)}</span>
      </div><div class="kids"></div>`;
    if (isDir) {
      const nm = el.querySelector('.fx-nm'), kids = el.querySelector('.kids');
      nm.onclick = () => {
        if (kids.dataset.open) { kids.innerHTML = ''; delete kids.dataset.open; nm.textContent = '▸ ' + it.имя; return; }
        kids.dataset.open = '1'; nm.textContent = '▾ ' + it.имя;
        fxTree(path, it.путь, kids, depth + 1, top);
      };
    }
    host.appendChild(el);
  };
  d.папки.forEach(x => row(x, true));
  d.файлы.forEach(x => row(x, false));
  if (d.ещё) host.insertAdjacentHTML('beforeend', `<div class="empty note" style="padding-left:${pad}px">// и ещё ${d.ещё}</div>`);
  if (!d.папки.length && !d.файлы.length) host.innerHTML = '<div class="empty note">// пусто</div>';
}

/* ---------- расход и карта активности ---------- */

export async function openSpend(cell, name) {
  paint({ kick: 'расход', title: name, sub: 'загружаю…', wide: true, html: '' });
  const r = await api('/api/facts?path=' + encodeURIComponent(cell.path));
  if (!r.ok) return;
  const d = (await r.json()).расход;
  if (!d) return paint({ kick: 'расход', title: name, wide: true, sub: 'ещё не посчитано',
    html: '<div class="empty note">// Транскрипты проекта разбирает отдельный процесс. Загляни через минуту.</div>' });
  const модели = Object.entries(d.модели || {});
  const maxM = Math.max(1, ...модели.map(([, v]) => v[1] + v[2] + v[3] + v[4]));
  const часы = d.часы || [], maxH = Math.max(1, ...часы);
  const дни = d.дни_недели || [], maxD = Math.max(1, ...дни);
  const инстр = Object.entries(d.инструменты || {}), maxI = Math.max(1, ...инстр.map(x => x[1]));
  const WD = ['пн', 'вт', 'ср', 'чт', 'пт', 'сб', 'вс'];
  const dt = t => t ? new Date(t * 1000).toLocaleString('ru-RU', { dateStyle: 'short', timeStyle: 'short' }) : '—';
  const bar = (label, v, max, col, right) => `<div class="fx-bar"><span title="${esc(label)}">${esc(label)}</span>
       <span class="track"><i style="width:${(v || 0) / Math.max(1, max) * 100}%;background:${col}"></i></span>
       <span style="text-align:right">${right}</span></div>`;
  const html = `<div class="fx-tiles">
      ${fxTile(fxTok(d.токенов), 'токенов всего')}
      ${fxTile(fxUsd(d.доллары), 'стоило бы по API')}
      ${fxTile(fxUsd(d.доллары_месяц), 'за 30 дней')}
      ${fxTile(fxUsd(d.доллары_неделя), 'за 7 дней')}
      ${fxTile(fxUsd(d.доллары_сутки), 'за сутки')}
      ${fxTile((d.сообщений || 0).toLocaleString('ru-RU'), 'ответов модели')}
      ${fxTile(d.сессий || 0, 'транскриптов')}
      ${fxTile(d.попадание_кэша != null ? d.попадание_кэша + '%' : '—', 'из кэша')}
      ${fxTile(d.на_сообщение ? fxTok(d.на_сообщение) : '—', 'контекста на ответ')}
      ${fxTile(d.активных_дней || 0, 'активных дней')}
    </div>
    <div class="fx-h">карта активности · клик по столбцу — приблизить (дни → часы → минуты)</div>
    <div class="fx-chart-ctl">
      <button data-fx="out">⤺ отдалить</button>
      <span id="fx-where"></span>
      <span style="flex:1"></span>
      <button data-m="tok" class="on">токены</button><button data-m="msg">ответы</button><button data-m="usd">$ API</button>
    </div>
    <canvas id="fx-chart"></canvas><div id="fx-tip"></div>
    <div class="fx-h">из чего токены</div>
    ${[['вход', d.вход], ['выход', d.выход], ['чтение кэша', d.кэш_чтение], ['запись кэша', d.кэш_запись]]
      .map(([k, v]) => bar(k, v, d.токенов, '#f59e0b', fxTok(v))).join('')}
    <div class="fx-h">модели · токены · стоило бы по API</div>
    ${модели.map(([m, v]) => bar(m.replace('claude-', ''), v[1] + v[2] + v[3] + v[4], maxM, '#a78bfa',
      fxTok(v[1] + v[2] + v[3] + v[4]) + ' · ' + fxUsd((d.доллары_по_моделям || {})[m] || 0))).join('')}
    <div class="fx-h">движки</div>
    ${Object.entries(d.движки || {}).map(([k, v]) => bar(k, v[1] + v[2] + v[3] + v[4], d.токенов, '#38bdf8',
      fxTok(v[1] + v[2] + v[3] + v[4]) + ' · ' + v[0] + ' отв.')).join('')}
    <div class="fx-h">по часам суток</div>
    ${часы.map((v, h) => bar(String(h).padStart(2, '0') + ':00', v, maxH, '#f97316', fxTok(v))).join('')}
    <div class="fx-h">по дням недели</div>
    ${дни.map((v, i) => bar(WD[i], v, maxD, '#22c55e', fxTok(v))).join('')}
    <div class="fx-h">инструменты</div>
    ${инстр.map(([k, v]) => bar(k, v, maxI, '#7a7a8a', String(v))).join('')}
    <div class="empty note">// Первый ответ ${dt(d.первое)}, последний ${dt(d.последнее)}.
      ${d.пиковый_день ? `Пиковый день ${esc(d.пиковый_день[0])}: ${fxTok(d.пиковый_день[1])}.` : ''}
      Ответ считается один раз, хотя в транскрипте он разбит на несколько строк.
      «Стоило бы по API» — по ценам Claude API для каждой модели, с чтением и
      записью кэша (5 мин ×1.25, 1 ч ×2 от цены входа); модели не Claude
      (openclaude на локальных и чужих) в сумму не входят.</div>`;
  paint({ kick: 'расход', title: name, wide: true,
    sub: `${fxTok(d.токенов)} токенов · ≈${fxUsd(d.доллары)} по API`,
    html: `<div class="fx-page">${html}</div>` });
  fxChart(cell.path);
}

async function fxChart(path) {
  const cv = document.getElementById('fx-chart');
  if (!cv) return;
  const ST = { stack: [], metric: 'tok' };
  const load = async (step, start, end) => {
    const r = await api(`/api/facts/activity?path=${encodeURIComponent(path)}&step=${step}&start=${start}&end=${end}`);
    return r.ok ? (await r.json()).ряд : [];
  };
  const now = Date.now() / 1000;
  const levels = { day: 86400, hour: 3600, minute: 60 };
  let view = { step: 'day', start: 0, end: now + 60, rows: await load('day', 0, now + 60) };
  const где = () => {
    const w = document.getElementById('fx-where');
    if (!w) return;
    const d = t => new Date(t * 1000);
    w.textContent = view.step === 'day' ? 'все дни'
      : view.step === 'hour' ? 'часы ' + d(view.start).toLocaleDateString('ru-RU')
      : 'минуты ' + d(view.start).toLocaleString('ru-RU', { dateStyle: 'short', timeStyle: 'short' });
  };
  const draw = () => {
    const dpr = devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
    cv.width = W * dpr; cv.height = H * dpr;
    const c = cv.getContext('2d'); c.scale(dpr, dpr); c.clearRect(0, 0, W, H);
    // Ось времени непрерывная: пустые дни/часы/минуты — пустые места, а не
    // сдвинутые столбцы, иначе паузы в работе не видны.
    const w = levels[view.step];
    const first = view.step === 'day' ? (view.rows[0]?.[0] ?? view.start) : view.start;
    const last = view.step === 'day' ? (view.rows.at(-1)?.[0] ?? view.start) + w : view.end;
    const n = Math.max(1, Math.round((last - first) / w));
    const idx = ST.metric === 'msg' ? 1 : ST.metric === 'usd' ? 3 : 2;
    const max = Math.max(1, ...view.rows.map(r => r[idx] || 0));
    const bw = (W - 40) / n;
    view.bars = [];
    c.fillStyle = ST.metric === 'usd' ? '#22c55e' : ST.metric === 'msg' ? '#38bdf8' : '#f59e0b';
    for (const r of view.rows) {
      const i = Math.round((r[0] - first) / w);
      const h = (r[idx] || 0) / max * (H - 30);
      const x = 30 + i * bw;
      c.fillRect(x, H - 18 - h, Math.max(1, bw - 1), h);
      view.bars.push({ x, w: Math.max(2, bw), r });
    }
    c.fillStyle = '#7a7a8a'; c.font = "10px 'IBM Plex Mono', monospace";
    const lab = t => view.step === 'day'
      ? new Date(t * 1000).toLocaleDateString('ru-RU', { day: '2-digit', month: '2-digit' })
      : new Date(t * 1000).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
    /*
     * Подписи оси — столько, сколько влезает по ширине. Прежде их было до
     * восьми при любой ширине, и на телефоне (366 точек) последние две
     * слипались в «20.0925.09»: крайнюю прижимало к правому краю, прямо на
     * соседку. Теперь число подписей — от ширины самой подписи с воздухом и
     * с запасом на это прижатие; каждая стоит серединой на своей отметке, не
     * выходя за края. Если соседки всё же сошлись (подписи разной ширины),
     * пропускается левая: конец оси нужнее.
     */
    const GAP = 12, lw = c.measureText(lab(last)).width;
    const room = lw + GAP + Math.max(0, lw / 2 - 8);
    const ticks = Math.max(1, Math.min(8, n, Math.floor((W - 40) / room)));
    const marks = [];
    for (let k = 0; k <= ticks; k++) {
      const s = lab(first + (last - first) * k / ticks), w = c.measureText(s).width;
      marks.push({ s, w, x: Math.max(2, Math.min(W - w - 2, 30 + (W - 40) * k / ticks - w / 2)) });
    }
    let right = Infinity;
    for (const m of marks.reverse()) {
      if (m.x + m.w + GAP > right) continue;
      c.fillText(m.s, m.x, H - 4);
      right = m.x;
    }
    const fmt = v => ST.metric === 'usd' ? fxUsd(v / 100) : ST.metric === 'msg' ? String(v) : fxTok(v);
    c.fillText(fmt(max), 2, 12);
    где();
  };
  const tip = document.getElementById('fx-tip');
  const hit = e => (view.bars || []).find(b => e.offsetX >= b.x && e.offsetX < b.x + b.w);
  cv.onmousemove = e => {
    const b = hit(e);
    if (!b) { tip.textContent = ''; return; }
    const t = new Date(b.r[0] * 1000);
    tip.textContent = `${view.step === 'day' ? t.toLocaleDateString('ru-RU') : t.toLocaleString('ru-RU')} · `
      + `${b.r[1]} ответов · ${fxTok(b.r[2])} токенов · ${fxUsd(b.r[3] / 100)} по API`;
  };
  cv.onclick = async e => {
    const b = hit(e);
    if (!b || view.step === 'minute') return;
    ST.stack.push(view);
    const step = view.step === 'day' ? 'hour' : 'minute';
    const start = b.r[0], end = start + levels[view.step];
    view = { step, start, end, rows: await load(step, start, end) };
    draw();
  };
  document.querySelector('[data-fx="out"]').onclick = () => {
    if (ST.stack.length) { view = ST.stack.pop(); draw(); }
  };
  document.querySelectorAll('[data-m]').forEach(bt => bt.onclick = () => {
    ST.metric = bt.dataset.m;
    document.querySelectorAll('[data-m]').forEach(x => x.classList.toggle('on', x === bt));
    draw();
  });
  draw();
}

