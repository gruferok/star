/*
 * Слой истории терминала — общий для панели на ПК и терминала на телефоне.
 *
 * Проект 4к (docs/terminal-2026-09-24.md §8, выбор человека 25.09). У Claude под
 * ConPTY строки выше окна в терминал не приходят никогда: разговор, переросший
 * окно, движок перерисовывает с верхней строки, и в прокрутке xterm лежат только
 * копии экрана от смен размера. Полная история есть только в транскрипте. Её и
 * показывает этот слой — поверх терминала, со своей прокруткой, тем же шрифтом и
 * той же палитрой. Прокрутку xterm и её обработчики слой не трогает.
 *
 * Слой, а не строки в самом xterm: в xterm нельзя вставить строки выше уже
 * написанных — каждая подгрузка «ещё раньше» была бы пересборкой терминала
 * (сброс, история, перерисовка), рывком на экране и помехой `прижать`/`листал`;
 * scrollback ограничен 20 000 строк; ходы после подключения в прокрутку xterm
 * не попадают вовсе. Слой дописывается снизу и подгружается сверху без
 * пересборки.
 *
 * Один модуль на ПК (index.html) и на телефоне (term-shell.html, берёт файл с
 * ПК по трубе, как facts-ui.js): две копии разошлись бы. Окружение подаёт тот,
 * кто подключает (`настроить`).
 *
 * Сервер — `GET /api/sessions/{sid}/history` (app/server.py, app/reader.py):
 * порции по 200 строк, не больше 512 КБ файла; курсор — смещение строки в
 * транскрипте и переписка (`cs`), он переходит через /clear в прежнюю
 * переписку вкладки.
 *
 * Верхняя половина файла — без DOM: её гоняет tools/check_history.py под node.
 */

export const ДОПИСЫВАТЬ_МС = 3000;     // дописывание снизу, только пока слой открыт
const ЗАКРЫТЬ_ПЕРЕКАТ = 120;          // точек прокрутки вниз у низа, чтобы закрыть
const ЗАКРЫТЬ_ПАЛЕЦ = 80;             // то же пальцем

/* ---------- чистая часть ---------- */

export const экран = s => String(s ?? '').replace(/[&<>"']/g,
  c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const дв = n => String(n).padStart(2, '0');

/*
 * Время записи: «14:03» сегодня, «24.09 14:03» в другой день, «24.09.2025
 * 14:03» в другой год. Сервер отдаёт время строки транскрипта (ISO) как есть.
 */
export function время(at, сейчас = new Date()) {
  if (!at) return '';
  const d = new Date(at);
  if (isNaN(d.getTime())) return '';
  const чч = `${дв(d.getHours())}:${дв(d.getMinutes())}`;
  if (d.toDateString() === сейчас.toDateString()) return чч;
  const дата = `${дв(d.getDate())}.${дв(d.getMonth() + 1)}`;
  return (d.getFullYear() === сейчас.getFullYear() ? дата : `${дата}.${d.getFullYear()}`) + ' ' + чч;
}

/*
 * Одна строка — разметкой. Раскладка та же, что у чтения чужой сессии
 * (`ansiLine` в index.html) и у самого Claude Code: «> запрос» белым,
 * «● ответ», «● Инструмент(аргумент)» с зелёной точкой, «⎿ первая строка
 * результата» тускло. Мышление и сводка /compact свёрнуты в одну строку и
 * раскрываются щелчком. Перед каждым запросом — тусклая черта со временем:
 * по ней видно, где ход начался.
 */
export function строкаHTML(r, сейчас = new Date()) {
  const т = экран(r.text);
  const к = r.kind, id8 = экран(String(r.cs || '').slice(0, 8));
  if (к === 'clear') {
    const в = время(r.at, сейчас);
    return `<div class="hi-r hi-sep" title="переписка ${id8}">── /clear ──${в ? ' ' + экран(в) + ' ──' : ''}</div>`;
  }
  if (к === 'start') {
    const в = время(r.at, сейчас);
    return `<div class="hi-r hi-sep">── начало переписки ${id8}${в ? ' · ' + экран(в) : ''} ──</div>`;
  }
  if (к === 'skip') return `<div class="hi-r hi-dim">${т}</div>`;
  if (к === 'tool') {
    const m = /^([^:]+):\s*([\s\S]*)$/.exec(r.text || '');
    return m
      ? `<div class="hi-r"><i class="hi-g">●</i> <b>${экран(m[1])}</b>(<span class="hi-dim">${экран(m[2])}</span>)</div>`
      : `<div class="hi-r"><i class="hi-g">●</i> <b>${т}</b></div>`;
  }
  if (к === 'result') return `<div class="hi-r hi-dim hi-res">  ⎿  ${т}</div>`;
  if (к === 'thinking' || к === 'compact') {
    const имя = к === 'thinking' ? 'мышление' : 'сжатие контекста';
    const тело = т ? `<div class="hi-body" hidden>${т}</div>` : '';
    return `<div class="hi-r"><div class="hi-fold${т ? '' : ' hi-empty'}"><i class="hi-y">✻</i> <span class="hi-dim">${имя}${т ? ' ▸' : ''}</span></div>${тело}</div>`;
  }
  if (r.role === 'user') {
    const в = время(r.at, сейчас);
    const черта = `<div class="hi-turn">──${в ? ' ' + экран(в) + ' ' : ''}──</div>`;
    return `${черта}<div class="hi-r hi-user"><span class="hi-dim">&gt;</span> ${т}</div>`;
  }
  if (r.role === 'system') return `<div class="hi-r"><i class="hi-y">✻</i> <span class="hi-dim">${т}</span></div>`;
  return `<div class="hi-r hi-ans"><i class="hi-g">●</i> ${т}</div>`;
}

export const строкиHTML = (rows, сейчас = new Date()) =>
  (rows || []).map(r => строкаHTML(r, сейчас)).join('');

/*
 * Порции с сервера и курсоры. Без DOM: `запрос(адрес)` — fetch окружения.
 *
 * `before` — откуда листать вверх (null — выше ничего нет, дошли до начала
 * первой переписки вкладки), `after` — откуда дописывать снизу. Запрос в
 * каждую сторону один за раз: курсор меняет только пришедший ответ, и повтор
 * той же порции дал бы строки дважды.
 */
export class Лента {
  constructor(запрос, sid) {
    this.запрос = запрос;
    this.sid = sid;
    this.before = null;
    this.after = null;
    this.chain = [];
    this.вверх = false;
    this.вниз = false;
  }

  async взять(q) {
    const п = new URLSearchParams();
    for (const [к, з] of Object.entries(q)) if (з !== undefined && з !== null && з !== '') п.set(к, String(з));
    const адрес = `/api/sessions/${encodeURIComponent(this.sid)}/history` + (п.toString() ? '?' + п : '');
    const r = await this.запрос(адрес);
    if (!r || !r.ok) {
      let detail = '';
      try { detail = (await r.json()).detail || ''; } catch { /* тело не JSON */ }
      const e = new Error(detail || `панель ответила ${r ? r.status : '—'}`);
      e.status = r ? r.status : 0;
      throw e;
    }
    const d = await r.json();
    if (Array.isArray(d.chain)) this.chain = d.chain;
    return d;
  }

  /* Хвост текущей переписки: последний экран слоя. */
  async начать() {
    const d = await this.взять({});
    this.before = d.before || null;
    this.after = d.after || null;
    return d.rows || [];
  }

  /* Порция выше; null — нечего или уже идёт. */
  async выше() {
    if (!this.before || this.вверх) return null;
    this.вверх = true;
    try {
      const d = await this.взять({ before: this.before.off, cs: this.before.cs });
      this.before = d.before || null;
      return d.rows || [];
    } finally {
      this.вверх = false;
    }
  }

  /*
   * Дописанное ниже. Пока сервер говорит «есть ещё» (`more`: порция упёрлась в
   * предел или переписка сменилась /clear), берём следующую сразу, а не через
   * 3 с — но не больше пяти порций за раз.
   */
  async ниже() {
    if (!this.after || this.вниз) return null;
    this.вниз = true;
    try {
      const всё = [];
      for (let i = 0; i < 5; i++) {
        const d = await this.взять({ after: this.after.off, cs: this.after.cs });
        if (d.after) this.after = d.after;
        всё.push(...(d.rows || []));
        if (!d.more) break;
      }
      return всё;
    } finally {
      this.вниз = false;
    }
  }
}

/*
 * Открывает ли колесо слой: вверх, когда вид xterm уже на самом верху, и не на
 * запасном экране (там колесо — дело программы). Слушатель пассивный и только
 * открывает — прокрутка xterm идёт своим чередом.
 */
export const колесоОткрывает = (e, буфер) =>
  !!(e && буфер && e.deltaY < 0 && буфер.viewportY === 0 && буфер.type !== 'alternate');

/* Shift+PageUp там же — как в обычном терминале листают вверх с клавиатуры. */
export const клавишаОткрывает = (e, буфер) =>
  !!(e && буфер && e.type === 'keydown' && e.key === 'PageUp' && e.shiftKey
     && !e.ctrlKey && !e.metaKey && !e.altKey
     && буфер.viewportY === 0 && буфер.type !== 'alternate');

const ЛИСТАТЬ = ['PageUp', 'PageDown', 'ArrowUp', 'ArrowDown', 'Home'];
const ВВОД = { Enter: '\r', Backspace: '\x7f', Tab: '\t' };

/*
 * Что делать с клавишей, пока слой открыт.
 *
 *  'искать'  — Ctrl+F: поиск по уже подгруженному, а не по xterm;
 *  null      — прочие сочетания с Ctrl/Alt/Meta: не наше (Ctrl+C копирует
 *              выделенное), и слой не закрывают;
 *  'закрыть' — Esc, End: к живому экрану; дальше клавиша не идёт — Esc в
 *              сессии Claude прервал бы ход;
 *  'листать' — PageUp/PageDown, стрелки вверх и вниз, Home: листают слой и в
 *              сессию не идут — стрелки в Claude листают его историю ввода;
 *  'ввод'    — всё прочее, что печатает (и Enter, Backspace, Tab): как в
 *              обычном терминале, ввод возвращает к концу — слой закрывается,
 *              а клавиша уходит в сессию;
 *  null      — одиночные Shift, Control, CapsLock и подобные.
 */
export function клавиша(e) {
  if (!e || e.type !== 'keydown') return null;
  const k = e.key;
  if ((e.ctrlKey || e.metaKey) && !e.altKey && ['f', 'F', 'а', 'А'].includes(k)) return 'искать';
  if (e.ctrlKey || e.metaKey || e.altKey) return null;
  if (k === 'Escape' || k === 'End') return 'закрыть';
  if (ЛИСТАТЬ.includes(k)) return 'листать';
  if ((k && k.length === 1) || k in ВВОД) return 'ввод';
  return null;
}

/* Что уходит в сессию за клавишей 'ввод', если фокус не в терминале. */
export const вводКлавиши = k => (k in ВВОД ? ВВОД[k] : (k && k.length === 1 ? k : ''));

/* ---------- слой: DOM ---------- */

/*
 * Окружение (`настроить`):
 *   api(адрес)       — fetch с доступом (ПК — с токеном, телефон — по трубе);
 *   терм()           — xterm, с которого берутся шрифт, кегль и палитра;
 *   куда             — над чем лежит слой (ПК — #term, телефон — body);
 *   закрыто()        — слой закрыт: к концу живого экрана (ПК: scrollToBottom
 *                      и `листал = false`, как при переходе на сессию);
 *   фокусВТерме()    — фокус ли сейчас в xterm (тогда клавиша ввода дойдёт до
 *                      него сама);
 *   ввод(данные)     — отправить в сессию то, что набрали, пока фокус был в
 *                      слое;
 *   телефон          — true: слой во весь экран, закрытие и пальцем.
 */
let окр = null;
let слой = null, прокрутка = null, верх = null, список = null, значок = null;
let поиск = null, поискПоле = null, поискСчёт = null;
let лента = null, таймер = null, открытSid = '', поколение = 0;
let перекат = 0, палецY = null, палецПуть = 0;

const СТИЛЬ = `
  .hi-layer { position:absolute; inset:0; z-index:30; display:none; flex-direction:column;
              background:var(--hi-bg,#000); color:var(--hi-fg,#fff); }
  .hi-layer.hi-fixed { position:fixed; z-index:20; }
  .hi-layer.on { display:flex; }
  .hi-scroll { flex:1; min-height:0; overflow-y:auto; overflow-x:hidden; padding:var(--hi-pad,10px 4px 6px 12px);
               font-family:var(--hi-font,monospace); font-size:var(--hi-size,13px); line-height:var(--hi-lh,1.25);
               -webkit-user-select:text; user-select:text; overscroll-behavior:contain; touch-action:pan-y; }
  .hi-top, .hi-sep, .hi-turn { color:var(--hi-dim,#666); }
  .hi-top { padding:2px 0 8px; }
  .hi-r { white-space:pre-wrap; word-break:break-word; overflow-wrap:anywhere; }
  .hi-user { color:var(--hi-white,#fff); margin:0 0 1em; }
  .hi-ans { margin-bottom:1em; }
  .hi-turn { margin-top:1em; }
  .hi-sep { margin:1.2em 0; text-align:left; }
  .hi-dim { color:var(--hi-dim,#666); }
  .hi-g { font-style:normal; color:var(--hi-green,#33ff33); }
  .hi-y { font-style:normal; color:var(--hi-yellow,#ffff33); }
  .hi-fold { cursor:pointer; }
  .hi-fold.hi-empty { cursor:default; }
  .hi-body { color:var(--hi-dim,#666); white-space:pre-wrap; margin:0 0 .6em 2ch; }
  .hi-hit { outline:1px solid #ff3d7f; outline-offset:1px; background:rgba(255,61,127,.12); }
  .hi-badge { position:absolute; right:14px; top:8px; z-index:2; font:10px var(--hi-font,monospace);
              color:var(--hi-dim,#666); background:rgba(0,0,0,.75); padding:2px 6px; border-radius:4px;
              pointer-events:none; }
  .hi-live { position:absolute; right:14px; bottom:10px; z-index:2; cursor:pointer;
             font:11px var(--hi-font,monospace); color:#000; background:var(--hi-green,#33ff33);
             border:0; border-radius:4px; padding:5px 10px; opacity:.85; }
  .hi-live:hover { opacity:1; }
  .hi-find { position:absolute; right:14px; top:30px; z-index:3; display:none; gap:6px; align-items:center;
             background:#0a0a0e; border:1px solid #2a2a36; border-radius:6px; padding:5px 7px; }
  .hi-find.on { display:flex; }
  .hi-find input { width:180px; background:#111; color:#fff; border:1px solid #2a2a36; border-radius:4px;
                   padding:3px 7px; font:12px var(--hi-font,monospace); outline:none; }
  .hi-find span { font:10px var(--hi-font,monospace); color:#888; min-width:44px; text-align:center; }
`;

export function настроить(окружение) {
  окр = окружение;
  if (typeof document === 'undefined') return;
  if (!document.getElementById('hi-style')) {
    const st = document.createElement('style');
    st.id = 'hi-style';
    st.textContent = СТИЛЬ;
    document.head.appendChild(st);
  }
  if (!настроить.клавиши) {
    // Перехват на окне, до xterm и до обработчиков панели: Esc в сессии
    // прервал бы ход, стрелки листали бы историю ввода движка.
    addEventListener('keydown', наКлавишу, true);
    настроить.клавиши = true;
  }
}

export const открыт = () => !!открытSid;
export const чей = () => открытSid;

function собрать() {
  if (слой) return;
  const куда = окр.куда || document.body;
  слой = document.createElement('div');
  слой.className = 'hi-layer' + (окр.телефон || куда === document.body ? ' hi-fixed' : '');
  слой.innerHTML = `
    <div class="hi-badge">⤒ история · Esc — к живому</div>
    <div class="hi-find"><input placeholder="искать в истории" spellcheck="false" autocomplete="off">
      <span>—</span></div>
    <div class="hi-scroll"><div class="hi-top">подгружаю…</div><div class="hi-list"></div></div>
    <button class="hi-live" title="к живому экрану (Esc, End)">⤓ живой экран</button>`;
  if (куда !== document.body && getComputedStyle(куда).position === 'static')
    куда.style.position = 'relative';
  куда.appendChild(слой);
  прокрутка = слой.querySelector('.hi-scroll');
  верх = слой.querySelector('.hi-top');
  список = слой.querySelector('.hi-list');
  значок = слой.querySelector('.hi-badge');
  поиск = слой.querySelector('.hi-find');
  поискПоле = поиск.querySelector('input');
  поискСчёт = поиск.querySelector('span');
  слой.querySelector('.hi-live').onclick = () => закрыть();

  // Свёрнутое раскрывается щелчком — делегатом, строки подгружаются порциями.
  список.addEventListener('click', e => {
    const f = e.target.closest && e.target.closest('.hi-fold');
    if (!f || f.classList.contains('hi-empty')) return;
    const тело = f.nextElementSibling;
    if (!тело) return;
    тело.hidden = !тело.hidden;
    const под = f.querySelector('.hi-dim');
    if (под) под.textContent = под.textContent.replace(/[▸▾]$/, тело.hidden ? '▸' : '▾');
  });

  прокрутка.addEventListener('scroll', () => { if (уВерха()) подгрузитьВыше(); }, { passive: true });

  // Прокрутка вниз, когда слой уже внизу, — к живому экрану. С запасом: иначе
  // тот же бросок колесом, что довёл до низа, закрывал бы слой на лету.
  прокрутка.addEventListener('wheel', e => {
    if (e.deltaY > 0 && уНиза()) {
      перекат += e.deltaY;
      if (перекат > ЗАКРЫТЬ_ПЕРЕКАТ) закрыть();
    } else перекат = 0;
  }, { passive: true });
  прокрутка.addEventListener('touchstart', e => {
    палецY = e.touches[0].clientY; палецПуть = 0;
  }, { passive: true });
  прокрутка.addEventListener('touchmove', e => {
    if (палецY === null) return;
    const y = e.touches[0].clientY, шаг = палецY - y;
    палецY = y;
    if (шаг > 0 && уНиза()) {
      палецПуть += шаг;
      if (палецПуть > ЗАКРЫТЬ_ПАЛЕЦ) { палецY = null; закрыть(); }
    } else палецПуть = 0;
  }, { passive: true });

  поискПоле.addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); искать(e.shiftKey); }
    else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); закрытьПоиск(); }
  });
  поискПоле.addEventListener('input', () => { найдено = -1; искать(false); });
}

const уВерха = () => прокрутка.scrollTop < прокрутка.clientHeight;
const уНиза = () => прокрутка.scrollTop + прокрутка.clientHeight >= прокрутка.scrollHeight - 2;

/* Шрифт, кегль и палитра — у живого xterm, в тот миг, когда слой открыли. */
function оформить() {
  const t = окр.терм && окр.терм();
  const o = (t && t.options) || {};
  const тема = o.theme || {};
  const s = слой.style;
  if (o.fontFamily) s.setProperty('--hi-font', o.fontFamily);
  if (o.fontSize) s.setProperty('--hi-size', o.fontSize + 'px');
  if (o.lineHeight) s.setProperty('--hi-lh', String(o.lineHeight));
  s.setProperty('--hi-bg', тема.background || '#000');
  s.setProperty('--hi-fg', тема.foreground || '#fff');
  s.setProperty('--hi-dim', тема.brightBlack || '#666');
  s.setProperty('--hi-green', тема.green || '#33ff33');
  s.setProperty('--hi-yellow', тема.yellow || '#ffff33');
  s.setProperty('--hi-white', тема.brightWhite || '#fff');
  const куда = окр.куда;
  if (куда && куда !== document.body) {
    const cs = getComputedStyle(куда);
    s.setProperty('--hi-pad', `${cs.paddingTop} ${cs.paddingRight} ${cs.paddingBottom} ${cs.paddingLeft}`);
  }
}

function верхнийТекст() {
  if (!лента) return;
  if (лента.before) { верх.style.display = ''; верх.textContent = 'подгружаю…'; }
  else верх.style.display = 'none';          // наверху строка «начало переписки» с сервера
}

/*
 * Открыть слой на его последнем экране — там, где последние записи
 * транскрипта. Это то же, что только что было на экране; ход, который ещё
 * идёт, в транскрипт не лёг — его видно на живом экране.
 */
export async function открыть(sid) {
  if (!окр || !sid) return;
  if (открытSid === sid) return;
  if (открытSid) закрыть({ тихо: true });
  собрать();
  const моё = ++поколение;
  открытSid = sid;
  перекат = 0;
  оформить();
  список.innerHTML = '';
  закрытьПоиск();
  верх.style.display = ''; верх.textContent = 'подгружаю…';
  слой.classList.add('on');
  лента = new Лента(окр.api, sid);
  try {
    const rows = await лента.начать();
    if (моё !== поколение) return;
    список.insertAdjacentHTML('beforeend', строкиHTML(rows));
    if (!rows.length && !лента.before)
      список.insertAdjacentHTML('beforeend', '<div class="hi-r hi-dim">// переписка ещё пуста</div>');
    значок.textContent = '⤒ история' + (лента.chain.length > 1 ? ` · переписок ${лента.chain.length}` : '')
      + ' · Esc — к живому';
    верхнийТекст();
    прокрутка.scrollTop = прокрутка.scrollHeight;
  } catch (e) {
    if (моё !== поколение) return;
    верх.textContent = '// история не открылась: ' + (e && e.message || e);
    return;
  }
  // Короткая переписка не даёт прокрутки — подгружаем выше сразу.
  подгрузитьВыше();
  таймер = setInterval(дописать, ДОПИСЫВАТЬ_МС);
}

export function закрыть(опц = {}) {
  if (!открытSid) return;
  открытSid = '';
  поколение++;
  clearInterval(таймер); таймер = null;
  лента = null;
  if (слой) { слой.classList.remove('on'); список.innerHTML = ''; }
  закрытьПоиск();
  if (!опц.тихо && окр && окр.закрыто) окр.закрыто();
}

export function переключить(sid) {
  if (открытSid) закрыть(); else открыть(sid);
}

/*
 * Порция выше, и так, пока верх ближе экрана: за экран до строки
 * «подгружаю…» уходит запрос. Место чтения сохраняется — прибавка высоты
 * уходит в `scrollTop`.
 */
async function подгрузитьВыше() {
  const моё = поколение;
  for (let i = 0; i < 40 && лента && лента.before && уВерха(); i++) {
    let rows;
    try {
      rows = await лента.выше();
    } catch (e) {
      if (моё !== поколение) return;
      if (e && e.status === 409) return перезагрузить();
      верх.textContent = '// порция не пришла: ' + (e && e.message || e);
      return;
    }
    if (моё !== поколение || rows === null) return;
    const было = прокрутка.scrollHeight;
    const где = прокрутка.scrollTop;
    список.insertAdjacentHTML('afterbegin', строкиHTML(rows));
    прокрутка.scrollTop = где + (прокрутка.scrollHeight - было);
    верхнийТекст();
  }
}

/*
 * Дописанное снизу — раз в ДОПИСЫВАТЬ_МС, только пока слой открыт. Стоит
 * слой внизу — остаётся внизу; человек поднялся выше — вниз его не тянем.
 */
async function дописать() {
  const моё = поколение;
  if (!лента) return;
  let rows;
  try {
    rows = await лента.ниже();
  } catch (e) {
    if (моё === поколение && e && e.status === 409) перезагрузить();
    return;                       // сбой связи — попробуем через 3 с
  }
  if (моё !== поколение || !rows || !rows.length) return;
  const внизу = уНиза();
  список.insertAdjacentHTML('beforeend', строкиHTML(rows));
  if (внизу) прокрутка.scrollTop = прокрутка.scrollHeight;
}

/* Курсор устарел (цепочка вкладки сменилась) — открыть заново. */
function перезагрузить() {
  const sid = открытSid;
  закрыть({ тихо: true });
  открыть(sid);
}

/* ---------- поиск по подгруженному ---------- */

let найдено = -1;

function открытьПоиск() {
  поиск.classList.add('on');
  поискПоле.focus();
  поискПоле.select();
}

function закрытьПоиск() {
  if (!поиск) return;
  поиск.classList.remove('on');
  for (const el of список.querySelectorAll('.hi-hit')) el.classList.remove('hi-hit');
  найдено = -1;
  поискСчёт.textContent = '—';
}

/* Enter — следующее совпадение вверх (свежее внизу), Shift+Enter — вниз. */
function искать(назад) {
  const q = поискПоле.value.trim().toLowerCase();
  for (const el of список.querySelectorAll('.hi-hit')) el.classList.remove('hi-hit');
  if (!q) { поискСчёт.textContent = '—'; return; }
  const все = [...список.querySelectorAll('.hi-r')].filter(el => el.textContent.toLowerCase().includes(q));
  if (!все.length) { поискСчёт.textContent = 'нет'; найдено = -1; return; }
  if (найдено < 0 || найдено >= все.length) найдено = все.length - 1;
  else найдено = назад ? (найдено + 1) % все.length : (найдено - 1 + все.length) % все.length;
  const el = все[найдено];
  el.classList.add('hi-hit');
  el.scrollIntoView({ block: 'center' });
  поискСчёт.textContent = `${найдено + 1}/${все.length}`;
}

/* ---------- клавиши, пока слой открыт ---------- */

function наКлавишу(e) {
  if (!открытSid || !слой) return;
  if (поиск && e.target === поискПоле) return;          // набор в поле поиска — его
  const что = клавиша(e);
  if (!что) return;
  if (что === 'искать') {
    e.preventDefault(); e.stopPropagation();
    return открытьПоиск();
  }
  if (что === 'закрыть') {
    e.preventDefault(); e.stopPropagation();
    return закрыть();
  }
  if (что === 'листать') {
    e.preventDefault(); e.stopPropagation();
    const экранВысота = прокрутка.clientHeight * 0.9;
    const строка = parseFloat(getComputedStyle(прокрутка).fontSize || '13') * 1.25;
    const k = e.key;
    if (k === 'Home') прокрутка.scrollTop = 0;
    else прокрутка.scrollTop += k === 'PageUp' ? -экранВысота : k === 'PageDown' ? экранВысота
      : k === 'ArrowUp' ? -3 * строка : 3 * строка;
    return;
  }
  // 'ввод': слой закрывается, клавиша уходит в сессию. Фокус в xterm — дойдёт
  // до него сама; иначе (щёлкнули в слой, чтобы выделить) — шлём её явно.
  const вТерме = !!(окр.фокусВТерме && окр.фокусВТерме());
  закрыть();
  if (!вТерме) {
    e.preventDefault(); e.stopPropagation();
    const d = вводКлавиши(e.key);
    if (d && окр.ввод) окр.ввод(d);
  }
}
