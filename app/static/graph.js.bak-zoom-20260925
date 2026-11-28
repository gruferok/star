/*
 * Карта офисов.
 *
 * Офис — не одна ячейка, а сросток: в середине сам офис со штатом и статусом,
 * вокруг по общим граням приклеены ячейки задач, хранилища, архива и по ячейке
 * на каждую живую сессию. У сессии, поднявшей субагентов, к ней прирастают их
 * ячейки. Так видно, из чего офис состоит и что в нём сейчас происходит, не
 * заглядывая внутрь одного шестиугольника.
 *
 * Сетка гексовая, координаты осевые: соседи считаются целыми числами, и
 * ячейки сходятся гранями без щелей и нахлёстов.
 *
 * Шина адресная. Провод между офисами появляется, только когда две сессии
 * действительно переписывались, и гаснет со временем.
 */

const TAU = Math.PI * 2;
const SQ3 = Math.sqrt(3);

const C = {
  void: '#030304', deep: '#0a0a0e', surface: '#101014', layer: '#16161c',
  border: '#1e1e28', pink: '#ff3d7f', white: '#f5f0f0', gray: '#7a7a8a',
  gray2: '#3a3a4a', live: '#22c55e', yellow: '#eab308', agent: '#a78bfa',
  archive: '#38bdf8', store: '#2dd4bf', red: '#f43f5e',
};

const R = 210;                    // описанный радиус одной ячейки
const HUB_R = 620;
// Радиус кружка группы по умолчанию, он же зона попадания. Настраивается
// ползунком «кружки» в окне групп (`graph.hubDot`): при 40 кружок на обзоре
// терялся рядом с офисами радиусом в сотни.
const HUB_DOT = 300;
/*
 * Размер узла парка на обзоре, он же зона попадания (`_farSize`). Офис на
 * обзоре рисуется во весь свой сросток — 0.78 его радиуса, на живой карте
 * 2026-09-24 это 731 у всех 65 офисов, — а узел, у которого сростка нет,
 * выходил одной ячейкой в 164: вчетверо с лишним мельче соседей, и на обзоре
 * его было не найти. По умолчанию — чуть меньше офиса, чтобы узел читался
 * как устройство рядом с офисами, а не как ещё один офис. Настраивается
 * ползунком «узлы» в окне групп (`graph.nodeSize`).
 */
const NODE_FAR = 640;
/*
 * Границы ползунка «узлы»: снизу — прежний размер одной ячейки, сверху —
 * крупнее самого широкого офиса. Общие с index.html (ползунок и его разбор),
 * а верхняя нужна и здесь: по ней `autosort` ставит столбик узлов, чтобы его
 * не пришлось раскладывать заново при каждом движении ползунка.
 */
export const NODE_MIN = 160;
export const NODE_MAX = 1200;
// Граница обзора и состава офисов по масштабу (см. `lod`): от неё же считается
// экранный размер узла, ниже которого он не сжимается при приближении.
const LOD1_K = 0.2;
const DAY = 86400;
const PAD = 18;                   // воздух между содержимым и гранью
const PARA_MIN = 60;              // уже этого строка абзаца не рисуется (`_para`)

// Осевые направления к соседям: вправо, вниз-вправо, вниз-влево, влево,
// вверх-влево, вверх-вправо. Порядок важен — по нему ищутся свободные места.
const DIR = [[1, 0], [0, 1], [-1, 1], [-1, 0], [0, -1], [1, -1]];

/*
 * Места плотной шестиугольной укладки, от середины наружу.
 *
 * Нужны затем, что группа должна читаться как скопление, а не как дуга. Пока
 * офисы раскладывались по кольцам внутри своего угла, самая большая группа
 * растягивалась почти на весь круг: шестьдесят ячеек на дуге в триста
 * градусов — это уже не группа, а лента, и глазом её границы не поймать.
 *
 * Соты выбраны не для красоты: у шестиугольника шесть равных соседей, и такая
 * укладка при том же шаге даёт самое плотное расположение без наложений.
 * Порядок — по расстоянию от середины, а внутри кольца по углу: так добавление
 * одного офиса не перекладывает всё скопление заново.
 */
function hexSlots(n, step) {
  const out = [];
  const ring = Math.ceil((Math.sqrt(Math.max(1, n) * 12 - 3) - 3) / 6) + 1;
  for (let q = -ring; q <= ring; q++)
    for (let r = -ring; r <= ring; r++) {
      const s = -q - r;
      const d = Math.max(Math.abs(q), Math.abs(r), Math.abs(s));
      if (d > ring) continue;
      out.push({ d, q, r,
                 x: step * (q + r / 2),
                 y: step * r * Math.sqrt(3) / 2 });
    }
  out.sort((a, b) => a.d - b.d
    || Math.atan2(a.y, a.x) - Math.atan2(b.y, b.x));
  return out.slice(0, n);
}

const STATE = {
  sending: { label: 'ОТПРАВЛЯЕТ', full: 'ОТПРАВЛЯЕТ', color: C.live },
  receiving: { label: 'ПОЛУЧАЕТ', full: 'ПОЛУЧАЕТ', color: C.archive },
  thinking: { label: 'ДУМАЕТ', full: 'ДУМАЕТ', color: C.yellow },
  writing: { label: 'ПИШЕТ', full: 'ПИШЕТ', color: C.store },
  idle: { label: 'ЖДЁТ', full: 'ЖДЁТ СООБЩЕНИЯ', color: C.gray },
};

// Как Claude Code называет состояние сессии и как это показывать.
const SESSION_STATE = {
  busy: 'thinking', shell: 'writing', idle: 'idle', waiting: 'receiving',
};

const KIND = {
  office: { kicker: 'офис', color: C.white },
  tasks: { kicker: 'задачи', color: C.yellow },
  store: { kicker: 'хранилище', color: C.store },
  journal: { kicker: 'архив сессий', color: C.archive },
  memory: { kicker: 'память каталога', color: '#f97316' },
  // Папка проекта как она есть и тепло в ней; расход токенов по транскриптам.
  facts: { kicker: 'факты', color: '#94a3b8' },
  spend: { kicker: 'расход', color: '#f59e0b' },
  session: { kicker: 'сессия', color: C.live },
  agent: { kicker: 'субагент', color: C.agent },
  // Запуск — постоянная ячейка, а не заглушка на месте отсутствующей сессии.
  // Пока он был заглушкой, поднять вторую сессию в работающем офисе было
  // негде: ячейка исчезала ровно тогда, когда запуск и нужен.
  launch: { kicker: 'запуск сессий', color: C.pink },
  custom: { kicker: 'своя ячейка', color: C.pink },
  // Узел парка — устройство, а не офис: одна ячейка без сростка.
  node: { kicker: 'узел', color: C.live },
};

// Слова и цвета состояния узла. «Занят хозяином» — не поломка: за машиной
// работает человек, и узел уступил ему; планировщик это отличает от
// недоступности так же, как глаз — по цвету.
const AVAIL_WORD = { free: 'СВОБОДЕН', yielding: 'УСТУПАЕТ', busy: 'ЗАНЯТ ХОЗЯИНОМ', unavailable: 'НЕДОСТУПЕН' };
const AVAIL_COLOR = { free: C.live, yielding: C.yellow, busy: C.pink, unavailable: C.gray2 };

/* --- геометрия ---------------------------------------------------------- */

function hexPath(c, x, y, s) {
  c.beginPath();
  for (let i = 0; i < 6; i++) {
    const a = Math.PI / 180 * (60 * i - 90);
    const px = x + s * Math.cos(a), py = y + s * Math.sin(a);
    i ? c.lineTo(px, py) : c.moveTo(px, py);
  }
  c.closePath();
}

/* Точное попадание в шестиугольник, а не в описанную окружность. */
function inHex(dx, dy, s) {
  const ax = Math.abs(dx), ay = Math.abs(dy), w = s * SQ3 / 2;
  return ax <= w && ay <= s * (1 - ax / (2 * w));
}

/* Полуширина гекса на высоте dy: к вершинам он сходится на нет. */
function halfW(dy, s = R) {
  const a = Math.abs(dy), full = s * SQ3 / 2;
  return a <= s / 2 ? full : Math.max(0, full * (s - a) / (s / 2));
}
const inner = (dy, s = R) => Math.max(0, halfW(dy, s) - PAD);

const axial = (q, r) => ({ dx: R * SQ3 * (q + r / 2), dy: R * 1.5 * r });

function fitText(c, t, maxW) {
  t = String(t ?? '');
  if (c.measureText(t).width <= maxW) return t;
  let s = t;
  while (s.length > 1 && c.measureText(s + '…').width > maxW) s = s.slice(0, -1);
  return s + '…';
}

/*
 * Перенос по словам, не больше `maxLines` строк. Ширина — число или функция
 * номера строки: в шестиугольнике строка на каждой высоте своей ширины.
 */
function wrapText(c, text, maxW, maxLines) {
  const wOf = typeof maxW === 'function' ? maxW : () => maxW;
  const words = String(text ?? '').split(/\s+/).filter(Boolean);
  const lines = [];
  let cur = '';
  for (let i = 0; i < words.length; i++) {
    const next = cur ? cur + ' ' + words[i] : words[i];
    if (c.measureText(next).width <= wOf(lines.length) || !cur) { cur = next; continue; }
    /*
     * Последняя строка забирает весь остаток, а обрезает его многоточие ниже:
     * видно, что абзац не кончился. Прежде в последнюю строку шло одно
     * следующее слово, остальное молча терялось, и обрубок читался как конец
     * фразы; а при одной строке предел не срабатывал вовсе.
     */
    if (lines.length === maxLines - 1) { cur = [cur, ...words.slice(i)].join(' '); break; }
    lines.push(cur);
    cur = words[i];
  }
  if (cur && lines.length < maxLines) lines.push(cur);
  if (lines.length === maxLines) lines[maxLines - 1] = fitText(c, lines[maxLines - 1], wOf(maxLines - 1));
  return lines;
}

const kb = n => n >= 1e6 ? (n / 1e6).toFixed(1) + ' МБ'
  : n >= 1e3 ? Math.round(n / 1e3) + ' КБ' : (n || 0) + ' Б';
const tok = n => n >= 1e9 ? (n / 1e9).toFixed(2) + 'B' : n >= 1e6 ? (n / 1e6).toFixed(2) + 'M'
  : n >= 1e3 ? Math.round(n / 1e3) + 'k' : String(n || 0);
const size = n => n >= 1e9 ? (n / 1e9).toFixed(1) + ' ГБ' : n >= 1e6 ? (n / 1e6).toFixed(0) + ' МБ'
  : n >= 1e3 ? Math.round(n / 1e3) + ' КБ' : (n || 0) + ' Б';
const num = n => (n || 0) >= 1e4 ? Math.round((n || 0) / 1e3) + 'k' : String(n || 0);
const money = n => (n || 0) >= 100 ? Math.round(n || 0).toLocaleString('ru-RU') : (n || 0).toFixed(2);
function ago(t) {
  const s = Date.now() / 1000 - t;
  return s < 90 ? 'только что' : s < 3600 ? Math.round(s / 60) + ' мин назад'
    : s < DAY ? Math.round(s / 3600) + ' ч назад' : Math.round(s / DAY) + ' дн назад';
}

/*
 * Цена переписки — двумя числами, а не одним.
 *
 * Первое сказал сервер, второе мы посчитали сами по объёму переписки. Смысл
 * именно в расхождении: пока источник один, заметить, что он врёт или молчит,
 * нечем. Поэтому они и не складываются — сумма спрятала бы ровно то, ради чего
 * второй счёт заведён. Отношение больше единицы — за разговор платят дороже,
 * чем он весит, и это нормально: контекст перечитывается на каждом ходу.
 */
const costText = s => {
  const c = s && s.cost;
  if (!c || !c.srv_total) return '';
  return `цена ${tok(c.srv_total)}${c.ratio ? ` · свой счёт ${tok(c.own_total)} (×${c.ratio})` : ''}`;
};

/*
 * Ведётся ли переписка из архива офиса сейчас — признак на каждую запись.
 *
 * Метки `live` мало: она значит «транскрипт писали в последние 120 с», а
 * живая сессия, ждущая человека, не пишет ничего и выглядит брошенной. Такую
 * узнаём по идентификатору среди живых сессий ячейки. Иначе «↺ поднять из
 * архива» и «⏵ возобновить» подняли бы вторую сессию поверх работающей на том
 * же транскрипте: 2026-09-24 так выглядели семь офисов из десяти, где сессия
 * работала. Одно правило на карту и панель (`index.html` берёт его отсюда);
 * у телефона то же самое своим кодом — `ведётся` в MainActivity.kt.
 */
export function runningIn(cell) {
  const sids = new Set((cell?.sessions || []).map(s => s.sid));
  return j => !!j.live || sids.has(j.full_id);
}

/* --- граф ---------------------------------------------------------------- */

export class Graph {
  constructor(canvas, opts = {}) {
    this.cv = canvas;
    this.ctx = canvas.getContext('2d');
    this.onPick = opts.onPick || (() => {});
    this.onZone = opts.onZone || (() => {});
    this.onMove = opts.onMove || (() => {});
    this.onHubMove = opts.onHubMove || (() => {});

    this.cells = new Map();
    /*
     * Яркость связей — множитель, а не набор готовых цветов. Линий на карте
     * втрое больше, чем ячеек: ветка к каждому офису, провод шины, свечение
     * середины. На шестидесяти офисах они сливаются в сетку, сквозь которую
     * не видно самих офисов, а на десяти, наоборот, теряются. Одно число
     * решает оба случая и не заставляет перекрашивать ничего по отдельности.
     */
    this.linkAlpha = 1;
    this.hubDot = HUB_DOT;
    this._nodeSize = NODE_FAR;
    this.hubs = [];
    this.busLinks = [];
    this.groups = [];
    // Наборы запуска из настроек сервера: их рисует ячейка запуска.
    this.launchers = {};
    this.view = { x: 0, y: 0, k: 0.24 };
    this.hover = null;
    this.selected = null;
    this.selectedSession = null;
    this.t = 0;
    this._needFit = true;
    this.pitch = R * 7;

    this._bind();
    this._resize();
    requestAnimationFrame(() => this._frame());
  }

  /*
   * Толщина линии в единицах карты. Не тоньше экранного пикселя при любом
   * масштабе, а на узком экране (телефон, `graph-shell.html` берёт этот же
   * файл) — вдвое тоньше: там карта всегда сильно отдалена, и обводки в
   * полтора-два пикселя рядом с крошечными ячейками выглядели жирными.
   */
  _lw() {
    const thin = (this.cv?.clientWidth || 1000) < 700 ? 0.5 : 1;
    return Math.max(1, this.px) * thin;
  }

  // Три уровня: обзор парка, состав офисов, содержимое ячеек.
  get lod() { return this.view.k < LOD1_K ? 0 : this.view.k < 0.55 ? 1 : 2; }

  /*
   * Размер узлов на обзоре. Радиус ячейки узла идёт следом: по нему `fit`
   * вписывает карту, `_pick` отсекает дальние ячейки, а `update` берёт шаг
   * раскладки, — и все они должны знать, сколько узел занимает на самом деле,
   * а не одну ячейку. Меняется ползунком, поэтому радиус правим сразу, не
   * дожидаясь следующего снимка состояния.
   */
  get nodeSize() { return this._nodeSize; }
  set nodeSize(v) {
    this._nodeSize = v;
    for (const c of this.cells.values()) if (c.is_node) c.radius = Math.max(R, v);
  }

  _bind() {
    const cv = this.cv;
    new ResizeObserver(() => this._resize()).observe(cv.parentElement);
    let drag = null;
    const SLOP = 6;      // экранных пикселей: меньше — это клик, а не протяжка
    cv.addEventListener('pointerdown', e => {
      const p = this._toWorld(e);
      const hit = this._pick(p.x, p.y);
      drag = hit?.hub
        ? { kind: 'hub', hub: hit.hub, ox: hit.hub.x - p.x, oy: hit.hub.y - p.y,
            sx: e.clientX, sy: e.clientY, moved: 0 }
        : hit
        ? { kind: 'cell', cell: hit.cell, hit,
            ox: hit.cell.tx - p.x, oy: hit.cell.ty - p.y,
            sx: e.clientX, sy: e.clientY, moved: 0 }
        : { kind: 'view', x: e.clientX, y: e.clientY,
            vx: this.view.x, vy: this.view.y,
            sx: e.clientX, sy: e.clientY, moved: 0,
            far: this._pickFar(p.x, p.y) };
      try { cv.setPointerCapture(e.pointerId); } catch { /* не беда */ }
    });
    cv.addEventListener('pointermove', e => {
      const p = this._toWorld(e);
      if (!drag) this.hover = this._pick(p.x, p.y) || this._pickFar(p.x, p.y);
      cv.style.cursor = drag && drag.moved > SLOP ? 'grabbing'
        : this.hover ? 'pointer' : 'grab';
      if (drag) {
        // Смещение от точки нажатия, а не длина пути: путь копит дрожание
        // руки, и обычный клик по значку переставал быть кликом.
        drag.moved = Math.max(drag.moved,
          Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy));
        if (drag.moved > SLOP) {
          if (drag.kind === 'hub') {
            drag.hub.x = p.x + drag.ox;
            drag.hub.y = p.y + drag.oy;
            drag.hub.pinned = true;
          } else if (drag.kind === 'cell') {
            drag.cell.tx = p.x + drag.ox;
            drag.cell.ty = p.y + drag.oy;
            drag.cell.x = drag.cell.tx;
            drag.cell.y = drag.cell.ty;
          } else {
            this.view.x = drag.vx + (e.clientX - drag.x);
            this.view.y = drag.vy + (e.clientY - drag.y);
          }
        }
      }
      this._tip(e);
    });
    const finish = e => {
      if (!drag) return;
      if (drag.kind === 'hub') {
        if (drag.moved > SLOP) this.onHubMove(drag.hub.name, drag.hub.x, drag.hub.y);
      } else if (drag.kind === 'cell' && drag.moved <= SLOP) {
        this.selected = drag.cell.path;
        this.onZone(drag.cell, drag.hit.node.kind, drag.hit.node.data);
      } else if (drag.kind === 'cell') {
        drag.cell.pinned = true;
        this.onMove(drag.cell.path, drag.cell.tx, drag.cell.ty);
      } else if (drag.far && drag.moved <= SLOP) {
        // Клик по краю офиса на обзоре — тот же клик по его середине.
        this.selected = drag.far.cell.path;
        this.onZone(drag.far.cell, drag.far.node.kind, drag.far.node.data);
      }
      drag = null;
      if (e && cv.hasPointerCapture?.(e.pointerId)) cv.releasePointerCapture(e.pointerId);
    };
    cv.addEventListener('pointerup', finish);
    cv.addEventListener('pointercancel', finish);
    cv.addEventListener('dblclick', e => {
      const p = this._toWorld(e);
      const hit = this._pick(p.x, p.y) || this._pickFar(p.x, p.y);
      if (!hit || hit.hub) return;
      /*
       * Офис теперь шире экрана, поэтому «приблизить» значит разное: на
       * середине офиса — показать его целиком, на любой другой ячейке —
       * подойти к ней вплотную, чтобы читалось содержимое.
       */
      if (hit.node.kind === 'office') this.zoomTo(hit.cell);
      else this.zoomToNode(hit.cell, hit.node);
    });
    cv.addEventListener('wheel', e => {
      e.preventDefault();
      const k = Math.min(2.4, Math.max(0.05, this.view.k * (e.deltaY < 0 ? 1.14 : 0.877)));
      this.view.x = e.offsetX - (e.offsetX - this.view.x) * (k / this.view.k);
      this.view.y = e.offsetY - (e.offsetY - this.view.y) * (k / this.view.k);
      this.view.k = k;
    }, { passive: false });
  }

  _resize() {
    const r = this.cv.parentElement.getBoundingClientRect();
    const dpr = devicePixelRatio || 1;
    this.cv.width = Math.max(1, r.width * dpr);
    this.cv.height = Math.max(1, r.height * dpr);
    this.cv.style.width = r.width + 'px';
    this.cv.style.height = r.height + 'px';
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    /*
     * Сцена меняет размер, когда снизу выезжает терминал. Раньше это ставило
     * флаг «вписать заново», и вид улетал на оркестратора ровно тогда, когда
     * открывали сессию. Держим центр экрана на прежней точке мира.
     */
    if (this.w) {
      this.view.x += (r.width - this.w) / 2;
      this.view.y += (r.height - this.h) / 2;
    }
    this.w = r.width; this.h = r.height;
  }

  _toWorld(e) {
    return { x: (e.offsetX - this.view.x) / this.view.k,
             y: (e.offsetY - this.view.y) / this.view.k };
  }

  /*
   * Попадание в ячейку — в ту, что нарисована сверху.
   *
   * `_frame` рисует ячейки в порядке Map, узлы идут последними, поэтому где
   * ячейки наложились, видна последняя. Раньше обход шёл по Map с начала и
   * брал первое совпадение — нижнюю ячейку. Пока узел вблизи был размером в
   * одну ячейку, этого не было видно, но теперь он держит экранный размер
   * обзора (`_nodeR`) и на живой карте 2026-09-24 при k 0.20–0.23 ложился
   * поверх «фактов» офиса consult. Клик по нарисованному pc открывал факты
   * consult, а протяжка утаскивала и сохраняла место consult. Так же ловились
   * нижние из наложенных друг на друга офисов (сетка с шагом 60 по всей карте:
   * около 165 точек на lod 1/2). Поэтому обходим с конца, как `_pickFar`.
   * Кружки групп по-прежнему ловятся первыми, хотя `_frame` рисует их под
   * ячейками: это прежнее решение, и эта правка его не трогала.
   */
  _pick(x, y) {
    // Узлы групп проверяем первыми: они мельче и часто лежат поверх ячеек.
    for (const hub of this.hubs)
      if (Math.hypot(x - hub.x, y - hub.y) <= this.hubDot) return { hub };
    if (this.lod === 0) {
      /*
       * На обзоре хватаем за середину, остальное нарисованное ловит
       * `_pickFar`. Середину берём только у верхнего офиса в этой точке:
       * иначе середина нижнего, закрытая верхним, всё равно ловилась бы
       * (узел pc в 1200 поверх середины consult). И не шире нарисованного:
       * узел, уменьшенный ползунком мельче ячейки, иначе открывался бы кликом
       * мимо себя.
       */
      const top = this._pickFar(x, y);
      if (!top) return null;
      const p = axial(top.node.q, top.node.r);
      return inHex(x - top.cell.x - p.dx, y - top.cell.y - p.dy,
                   Math.min(R, this._farSize(top.cell)) * 0.98) ? top : null;
    }
    const cells = [...this.cells.values()];
    for (let i = cells.length - 1; i >= 0; i--) {
      const cell = cells[i];
      // Сначала грубо по кластеру, потом точно по конкретной ячейке.
      if (Math.hypot(x - cell.x, y - cell.y) > cell.radius + R) continue;
      for (const n of cell.cluster) {
        const p = axial(n.q, n.r);
        // Узел — во весь свой размер (`_nodeR`), остальные ячейки — обычные.
        const s = n.kind === 'node' ? this._nodeR() : R;
        if (inHex(x - cell.x - p.dx, y - cell.y - p.dy, s * 0.98))
          return { cell, node: n };
      }
    }
    return null;
  }

  /*
   * Размер ячейки на обзоре: офис — одна ячейка во весь сросток (см.
   * `_office`), узел — свой настраиваемый размер (`nodeSize`). Через эту же
   * функцию рисует `_office` и попадает `_pickFar`, поэтому нарисованное и
   * кликабельное не расходятся.
   */
  _farSize(cell) { return cell.is_node ? this._nodeSize : cell.radius * 0.78; }

  /*
   * Размер узла при нынешнем масштабе.
   *
   * На обзоре — `nodeSize`. Дальше узел рисуется одной обычной ячейкой, и
   * будь он там просто в радиус ячейки, при переходе через границу обзора
   * он сжимался бы на экране втрое, стоит приблизить карту на одно деление
   * колеса: при 640 — со 128 точек до 42. Офис в этот миг, наоборот,
   * раскрывается в сросток и растёт. Поэтому ниже границы узел держит тот
   * экранный размер, с которым ушёл с обзора, а в мире ужимается, пока не
   * станет обычной ячейкой — дальше растёт с масштабом, как все. Разметка
   * содержимого та же, что у ячейки, только увеличена (`_node`).
   */
  _nodeR() {
    if (this.lod === 0) return this._nodeSize;
    return Math.max(R, this._nodeSize * LOD1_K / this.view.k);
  }

  /*
   * Попадание в офис на обзоре — по тому, что нарисовано.
   *
   * `_pick` на этом уровне ловит одну середину размером с обычную ячейку, а
   * нарисован офис во весь свой сросток: замер 2026-09-24 — отзывалась лишь
   * четверть ширины шестиугольника, клик по остальному уходил в протяжку
   * вида, и офис не открывался. Этот поиск — только для клика, двойного
   * клика и подсказки. Протяжку он не трогает нарочно: офисы на обзоре
   * занимают почти весь экран, и хватай протяжка за край — карту стало бы
   * не сдвинуть, не утащив по дороге какой-нибудь офис.
   *
   * Где офисы наложились, берём верхний — последний в обходе `cells`: в том
   * же порядке их рисует `_frame`, и заливка у них сплошная. Ближайший центр
   * тут не годится: 2026-09-24 на живой раскладке в девяти парах наложенных
   * офисов клик по видимому открывал того, что под ним, — вместе с его
   * кнопками запуска.
   */
  _pickFar(x, y) {
    if (this.lod !== 0) return null;
    let top = null;
    for (const cell of this.cells.values())
      if (inHex(x - cell.x, y - cell.y, this._farSize(cell))) top = cell;
    return top && { cell: top, node: top.cluster[0] };
  }

  _tip(e) {
    const el = document.getElementById('tip');
    if (!this.hover) { el.style.display = 'none'; return; }
    const k = t => `<span class="kick">// ${t}</span>`;
    if (this.hover.hub) {
      const h = this.hover.hub;
      el.innerHTML = k('группа') + `<b>${h.name}</b><br>${h.count} офисов<br>`
        + `<span class="dimmed">можно перетащить${h.pinned ? ' · положение сохранено' : ''}</span>`;
      el.style.display = 'block';
      el.style.left = Math.min(e.offsetX + 18, this.w - 280) + 'px';
      el.style.top = Math.min(e.offsetY + 18, this.h - 180) + 'px';
      return;
    }
    const { cell, node } = this.hover;
    const d = node.data || {};
    let html;

    if (node.kind === 'session') {
      const st = STATE[SESSION_STATE[d.status] || 'idle'];
      const s = d.stats || {};
      html = k(d.managed ? 'управляемая сессия' : 'сессия')
        + `<b>${d.name || d.sid?.slice(0, 8)}</b><br>${st.full.toLowerCase()}<br>`
        + `контекст ${tok(s.ctx_tokens)} · файлов ${s.files_read || 0}<br>`
        + `ходов ${s.turns || 0} · вызовов ${s.tool_calls || 0}<br>`
        + (costText(s) ? `${costText(s)}<br>` : '')
        + `<span class="dimmed">${d.managed ? 'клик — терминал' : 'клик — читать переписку'}</span>`;
    } else if (node.kind === 'agent') {
      const st = STATE[d.state || 'idle'];
      html = k('субагент') + `<b>${d.id}</b><br>${st.full.toLowerCase()}<br>`
        + `${kb(d.size)}<br><span class="dimmed">${d.task || 'задача не прочитана'}</span>`;
    } else if (node.kind === 'tasks') {
      const open = (cell.tasks || []).filter(t => t.status !== 'done');
      html = k('глобальные задачи') + `<b>${open.length} в работе</b><br>`
        + (open.slice(0, 5).map(t => `◻ ${t.title}`).join('<br>') || 'пусто');
    } else if (node.kind === 'store') {
      const act = (cell.knowledge || []).reduce((s, x) => s + (x.size || 0), 0);
      html = k('хранилище знаний') + `<b>${cell.knowledge?.length || 0} разделов</b><br>`
        + `активные ${kb(act)} · в архиве ${kb(cell.archive?.packed || 0)}<br>`
        + `<span class="dimmed">клик — оглавление и содержимое</span>`;
    } else if (node.kind === 'journal') {
      html = k('архив сессий') + `<b>${cell.journal?.length || 0} записей</b><br>`
        + `<span class="dimmed">субагенты, до компакта и clear</span>`;
    } else if (node.kind === 'memory') {
      const m = cell.memory || {};
      html = k('память каталога') + `<b>${m.count || 0} записей · ${kb(m.bytes || 0)}</b><br>`
        + `общая на все сессии проекта<br>`
        + ((m.files || []).slice(0, 4).map(f => `◻ ${f.title}`).join('<br>') || 'пусто')
        + `<br><span class="dimmed">клик — читать и чистить</span>`;
    } else if (node.kind === 'launch') {
      const eng = Object.keys(this.launchers || {});
      const running = runningIn(cell);
      const idle = (cell.journal || []).filter(j => !running(j)).length;
      html = k('запуск сессий') + `<b>${eng.join(' · ') || 'claude'}</b><br>`
        + `новая или продолжить последнюю<br>`
        + `<span class="dimmed">в архиве ${idle} для возобновления · клик — открыть</span>`;
    } else if (node.kind === 'node') {
      const inv = cell.inventory || {};
      const b = cell.bench;
      html = k('узел') + `<b>${cell.name}</b> · ${cell.platform}/${cell.arch}<br>`
        + `${inv.cpu_model || '?'} · ${inv.threads || '?'} потоков · ${Math.round((inv.mem_total_mb || 0) / 1024)} ГБ<br>`
        + `${AVAIL_WORD[cell.avail] || cell.avail}${cell.reason ? ' (' + cell.reason + ')' : ''}<br>`
        + (b ? `очко ${Math.round(b.score)} · устойчивость ${(b.sustain ?? 1).toFixed(2)}` : 'бенчмарка ещё не было')
        + ((cell.jobs || []).length ? `<br>задачи: ${cell.jobs.map(j => j.name).join(', ')}` : '')
        + `<br><span class="dimmed">клик — карточка узла</span>`;
    } else {
      html = k(cell.grp || cell.group) + `<b>${cell.space?.label || cell.name}</b><br>
        <span class="dimmed">${cell.path}</span><br>
        ${cell.sessions?.length || 0} сессий сейчас · ${cell.sessions_total || 0} в архиве<br>
        <span class="dimmed">клик — меню и запуск · двойной клик — войти в офис</span>`;
    }
    el.innerHTML = html;
    el.style.display = 'block';
    el.style.left = Math.min(e.offsetX + 18, this.w - 280) + 'px';
    el.style.top = Math.min(e.offsetY + 18, this.h - 180) + 'px';
  }

  zoomTo(cell) {
    const span = (cell.radius + R) * 2.15;
    this.view.k = Math.min(1.1, Math.max(0.3, Math.min(this.w, this.h - 60) / span));
    this.view.x = this.w / 2 - cell.tx * this.view.k;
    this.view.y = this.h / 2 - cell.ty * this.view.k;
    this.selected = cell.path;
  }

  zoomToNode(cell, node) {
    const p = axial(node.q, node.r);
    this.view.k = 1.0;                       // масштаб, на котором текст читается
    this.view.x = this.w / 2 - (cell.tx + p.dx) * this.view.k;
    this.view.y = this.h / 2 - (cell.ty + p.dy) * this.view.k;
    this.selected = cell.path;
  }

  fit() {
    const all = [...this.cells.values()];
    if (!all.length || !this.w) return;
    const pad = R * 2;
    const x0 = Math.min(...all.map(c => c.tx - c.radius)) - pad;
    const x1 = Math.max(...all.map(c => c.tx + c.radius)) + pad;
    const y0 = Math.min(...all.map(c => c.ty - c.radius)) - pad;
    const y1 = Math.max(...all.map(c => c.ty + c.radius)) + pad;
    this.view.k = Math.max(0.05, Math.min(0.9, Math.min(this.w / (x1 - x0), this.h / (y1 - y0))));
    this.view.x = this.w / 2 - ((x0 + x1) / 2) * this.view.k;
    this.view.y = this.h / 2 - ((y0 + y1) / 2) * this.view.k;
  }

  // --- состав офиса ------------------------------------------------------

  /*
   * Разложить офис по гексовой сетке. Постоянные ячейки занимают
   * закреплённые места, чтобы взгляд не искал их заново в каждом офисе,
   * сессии садятся в оставшиеся, а субагенты прирастают к своей сессии.
   */
  _cluster(cell, managedPids) {
    const used = new Map();
    const list = [];
    const put = (q, r, kind, data) => {
      const node = { q, r, kind, data };
      used.set(q + ',' + r, node);
      list.push(node);
      return node;
    };
    const free = (q, r) => {
      for (const [dq, dr] of DIR) {
        const nq = q + dq, nr = r + dr;
        if (!used.has(nq + ',' + nr)) return [nq, nr];
      }
      return null;
    };

    /*
     * Узел — одна ячейка без сростка: ни задач, ни архива, ни сессий. Данные
     * ячейки — запись узла из снимка, а не сама ячейка: ячейка ссылается на
     * себя через `cluster` и `hub`, и оболочка телефона, которая везёт данные
     * нажатия в JSON (`graph-shell.html`), падала на тычке по узлу с
     * «Converting circular structure to JSON». Панели всё равно: карточка
     * узла читает те же поля записи.
     */
    if (cell.is_node) {
      put(0, 0, 'node', cell.raw || cell);
      cell.cluster = list;
      cell.radius = Math.max(R, this._nodeSize);
      return list;
    }

    put(0, 0, 'office');
    put(0, -1, 'tasks');
    put(1, -1, 'store');
    put(-1, 0, 'journal');
    put(-1, 1, 'memory');
    put(0, 1, 'launch');
    // Второе кольцо, над задачами и хранилищем: данные о проекте, а не работа
    // в нём, — место спокойное, сессии садятся по другую сторону.
    put(0, -2, 'facts');
    put(1, -2, 'spend');

    // Свои ячейки офиса ставятся туда, куда попросили, если место свободно.
    for (const custom of cell.cells || []) {
      const at = custom.at;
      if (at && !used.has(at.join(','))) put(at[0], at[1], 'custom', custom);
      else {
        const spot = free(0, 0) || free(0, -1);
        if (spot) put(spot[0], spot[1], 'custom', custom);
      }
    }

    const sessions = (cell.sessions || []).map(s => ({
      ...s, managed: managedPids.has(s.pid),
    }));
    // Свободные места первого кольца, затем второго — по часовой от правого.
    const SEATS = [[1, 0], [2, -1], [1, 1], [-1, 2],
                   [2, 0], [0, 2], [-2, 1], [-2, 2]];
    let seat = 0;
    for (const s of sessions.slice(0, SEATS.length)) {
      while (seat < SEATS.length && used.has(SEATS[seat].join(','))) seat++;
      if (seat >= SEATS.length) break;
      const [q, r] = SEATS[seat++];
      const node = put(q, r, 'session', s);
      for (const a of (s.subagents || []).slice(0, 3)) {
        const spot = free(node.q, node.r);
        if (!spot) break;
        // Движок родителя: транскрипт субагента лежит в его корне.
        put(spot[0], spot[1], 'agent', { ...a, parent: s.sid, engine: s.engine });
      }
    }

    cell.cluster = list;
    cell.radius = Math.max(...list.map(n => {
      const p = axial(n.q, n.r);
      return Math.hypot(p.dx, p.dy);
    })) + R;
    return list;
  }

  // --- раскладка ---------------------------------------------------------

  update(projects, sessions, busLinks, groups, nodes = []) {
    this.busLinks = busLinks || [];
    this.groups = groups || [];
    const groupColor = new Map(this.groups.filter(g => g.color).map(g => [g.name, g.color]));
    // Процессы управляемых сессий супервизор знает по pid — только к ним
    // можно подключиться терминалом. Берём всё дерево процессов: у openclaude
    // движок живёт не в том процессе, которым его завели, и по одному pid
    // своя же сессия выглядела на карте чужой.
    const managedPids = new Set(
      (sessions || []).filter(s => s.alive)
        .flatMap(s => [s.pid, ...(s.pids || [])]).filter(Boolean));

    /*
     * Скрытие убирает офис из парка, но не работающую в нём сессию:
     * иначе живая сессия исчезает с карты целиком, а её и надо видеть.
     */
    /*
     * Оркестратор — такой же офис, просто стоящий в середине. Из сектора
     * групп он выведен: у него нет соседей по ветке, вокруг него растёт
     * весь остальной парк.
     */
    // Узлы — ячейки верхнего уровня без сростка: у них нет ни задач, ни
    // архива, зато есть положение и группа, как у офиса. Путь с префиксом
    // node: — чтобы страница отличала их в onMove и openZone.
    const nodeCells = (nodes || []).map(n => ({
      ...n, raw: n, path: 'node:' + n.id, is_node: true, name: n.name,
      grp: n.grp || 'узлы', sessions: [], sessions_total: 0,
    }));
    const all = [...projects.filter(p => !p.hidden || p.live), ...nodeCells];
    const orc = all.find(p => p.is_orchestrator) || null;
    const visible = all.filter(p => !p.is_orchestrator);
    this.orcPath = orc?.path || null;
    /*
     * Раскладка обязана быть стабильной: снимок приходит каждые две секунды,
     * и если положение зависит от живости, офисы разъезжаются при каждом
     * мигании. Группа и порядок берутся только из неизменных признаков.
     */
    const groupOf = p => p.grp || p.space?.group || (p.favorite ? 'избранное' : 'парк');

    const byGroup = new Map();
    for (const p of visible) {
      const g = groupOf(p);
      if (!byGroup.has(g)) byGroup.set(g, []);
      byGroup.get(g).push(p);
    }
    const rankOf = name => {
      const g = this.groups.find(x => x.name === name);
      return g ? g.rank : (name === 'избранное' ? -1 : 0);
    };
    const groupList = [...byGroup.entries()].sort((a, b) =>
      rankOf(a[0]) - rankOf(b[0]) || b[1].length - a[1].length
      || a[0].localeCompare(b[0]));

    // Сначала собираем состав офисов: от него зависит шаг раскладки.
    const seen = new Set();
    for (const p of all) {
      const cell = this.cells.get(p.path) || { path: p.path, x: 0, y: 0, cluster: [] };
      Object.assign(cell, p);
      this._cluster(cell, managedPids);
      this.cells.set(p.path, cell);
      seen.add(p.path);
    }
    for (const key of [...this.cells.keys()]) if (!seen.has(key)) this.cells.delete(key);

    // Шаг между офисами — по самому большому кластеру: так ни один сросток
    // не наезжает на соседний, сколько бы сессий в нём ни было.
    const maxR = Math.max(R * 2, ...[...this.cells.values()].map(c => c.radius));
    this.pitch = maxR * 2 + R * 0.8;
    const orcCell = orc ? this.cells.get(orc.path) : null;
    if (orcCell) { orcCell.tx = 0; orcCell.ty = 0; }
    const ring0 = Math.max(HUB_R * 2.4, this.pitch * 1.1,
                           (orcCell ? orcCell.radius : 0) + maxR + R);

    const raw = groupList.map(([, l]) => Math.max(0.09, l.length / visible.length));
    const norm = raw.reduce((a, b) => a + b, 0);
    const spans = raw.map(v => TAU * v / norm);

    this.hubs = [];
    let angle = -Math.PI / 2;

    groupList.forEach(([name, list], gi) => {
      const span = spans[gi];
      const mid = angle + span / 2;
      const tint = groupColor.get(name) || `hsl(${(gi * 61 + 330) % 360} 72% 58%)`;
      /*
       * Узел группы стоит за пределами кластера оркестратора: при прежнем
       * радиусе он оказывался прямо под его ячейками и был недоступен.
       * Заданное руками положение побеждает расчётное.
       */
      const minR = (orcCell ? orcCell.radius : 0) + this.hubDot * 3;
      const hubR = Math.max(minR, HUB_R * (1 - 0.25 * (span / TAU)));
      const saved = this.groups.find(g => g.name === name);
      const prev = this.hubs.find(h => h.name === name);
      const hub = {
        name, tint, count: list.length, cells: [],
        pinned: !!(prev?.pinned) || (saved?.hx != null),
        x: prev?.pinned ? prev.x : saved?.hx != null ? saved.hx : Math.cos(mid) * hubR,
        y: prev?.pinned ? prev.y : saved?.hy != null ? saved.hy : Math.sin(mid) * hubR,
      };
      this.hubs.push(hub);

      // Узкому сектору не хватает дуги, чтобы вместить офис целиком. Вместо
      // того чтобы отнимать угол у соседей, отодвигаем группу дальше: там та
      // же доля круга даёт нужную длину дуги.
      const startR = Math.max(ring0, (this.pitch / span) * 1.02);
      list.sort((a, b) => (b.favorite ? 1 : 0) - (a.favorite ? 1 : 0)
        || a.name.localeCompare(b.name));

      let idx = 0, ring = 0;
      while (idx < list.length) {
        const radius = startR + ring * this.pitch;
        const perRing = Math.max(1, Math.floor((span * radius) / this.pitch));
        const take = Math.min(perRing, list.length - idx);
        for (let i = 0; i < take; i++) {
          const p = list[idx++];
          const a = take === 1 ? mid : angle + span * ((i + 0.5) / take);
          const tx = Math.cos(a) * radius, ty = Math.sin(a) * radius;
          const cell = this.cells.get(p.path);
          // Позиция, заданная руками, побеждает автоматическую раскладку.
          const px = p.px != null ? p.px : tx, py = p.py != null ? p.py : ty;
          if (!cell.pinned) { cell.tx = px; cell.ty = py; }
          if (cell.x === 0 && cell.y === 0) { cell.x = cell.tx; cell.y = cell.ty; }
          cell.group = name; cell.tint = tint; cell.hub = hub;
          hub.cells.push(cell);
        }
        ring++;
      }
      angle += span;
    });

    if (this._needFit && this.cells.size) { this.fit(); this._needFit = false; }
  }

  /*
   * Разложить парк заново: каждой группе свой сектор, внутри сектора — плотное
   * скопление, а не дуга.
   *
   * Автоматическая раскладка расставляет офисы кольцами внутри угла группы, и
   * пока групп мало, самая большая растягивается почти на весь круг. Тогда
   * «группа» перестаёт читаться: ячейки идут лентой, и где кончается одна и
   * начинается другая — видно только по цвету.
   *
   * Здесь угол по-прежнему делится по числу офисов, но офисы внутри садятся
   * сотами вокруг одной точки. Получается то, что и просят глазом: в каждую
   * сторону от оркестратора — своё скопление.
   *
   * Возвращает разложенное, чтобы вызывающий сохранил это на сервере: иначе
   * следующий снимок состояния вернёт всё как было.
   */
  autosort() {
    /*
     * Узлы в скопления не идут: они не офисы, и в секторе «узлы» смотрелись
     * бы как ещё одна группа проектов. Их место — столбик у правого края
     * парка, после того как офисы разложены.
     */
    const nodeCells = [...this.cells.values()].filter(c => c.is_node)
      .sort((a, b) => String(a.name).localeCompare(String(b.name)));
    const officesOf = hub => hub.cells.filter(c => !c.is_node);
    const groups = this.hubs.filter(h => officesOf(h).length);
    if (!groups.length && !nodeCells.length) return { offices: [], groups: [], nodes: [] };
    const orcR = this.cells.get(this.orcPath)?.radius || R * 2;
    const GAP = R * 0.9;                   // воздух между скоплениями

    /*
     * Шаг внутри скопления — по самой крупной ячейке ЭТОЙ группы, а не всего
     * парка. Общий шаг берётся от самого большого сростка на карте, и один
     * офис с пятью сессиями разрежал бы этим все скопления разом: соседи
     * расходятся на его ширину, хотя сами узкие.
     */
    const blobs = groups.map(g => {
      const cells = officesOf(g);
      const cellR = Math.max(R, ...cells.map(c => c.radius || R));
      const step = cellR * 2 + GAP;
      const slots = hexSlots(cells.length, step);
      return { slots, step,
               rad: slots.reduce((m, s) => Math.max(m, Math.hypot(s.x, s.y)), 0) + cellR };
    });

    /*
     * Кольцо, на котором стоят скопления, — наименьшее, куда они все влезают.
     *
     * Скопление радиуса r на расстоянии D занимает угол 2·asin(r/D): чем
     * дальше кольцо, тем меньше углового места нужно каждому. Значит есть
     * наименьшее D, при котором сумма этих углов ещё укладывается в круг, и
     * ищется оно делением пополам. Прежде расстояние выводилось из условия
     * для пары соседей — и на десятке групп разносило карту на десятки тысяч
     * единиц, потому что условие для самой тесной пары применялось ко всем.
     *
     * Заодно это и есть «делить круг по числу офисов»: радиус скопления
     * растёт с числом ячеек, а вместе с ним и занятый угол.
     */
    const need = D => blobs.reduce(
      (s, b) => s + 2 * Math.asin(Math.min(1, (b.rad + GAP) / D)), 0);
    let lo = orcR + Math.max(0, ...blobs.map(b => b.rad)) + GAP;
    let D = lo;
    if (need(lo) > TAU) {
      let hi = lo;
      while (need(hi) > TAU && hi < 1e7) hi *= 1.6;
      for (let i = 0; i < 60; i++) {
        const mid = (lo + hi) / 2;
        if (need(mid) > TAU) lo = mid; else hi = mid;
      }
      D = hi;
    }

    // Занятые углы, а остаток круга поровну между группами — иначе при одной
    // большой группе все прочие сбились бы в кучу с одного бока.
    const widths = blobs.map(b => 2 * Math.asin(Math.min(1, (b.rad + GAP) / D)));
    const slack = Math.max(0, TAU - widths.reduce((a, b) => a + b, 0)) / groups.length;

    const offices = [], hubs = [];
    let angle = -Math.PI / 2;
    groups.forEach((hub, gi) => {
      const mid = angle + slack / 2 + widths[gi] / 2;
      angle += slack + widths[gi];
      const step = blobs[gi].step;
      const cx = Math.cos(mid) * D, cy = Math.sin(mid) * D;
      // Живые и отмеченные звездой — к середине скопления: на них смотрят чаще,
      // а середина ближе к оркестратору и не теряется на краю.
      const list = officesOf(hub).sort((a, b) =>
        (b.sessions?.length || 0) - (a.sessions?.length || 0)
        || (b.favorite ? 1 : 0) - (a.favorite ? 1 : 0)
        || String(a.name).localeCompare(String(b.name)));
      list.forEach((cell, i) => {
        const s = blobs[gi].slots[i];
        cell.tx = cx + s.x;
        cell.ty = cy + s.y;
        cell.pinned = true;
        offices.push({ path: cell.path, px: cell.tx, py: cell.ty });
      });
      // Узел группы встаёт между оркестратором и скоплением, на той же оси:
      // подпись группы читается перед её офисами, а не поверх них.
      const hubD = Math.max(orcR + this.hubDot * 3, D - blobs[gi].rad - GAP * 0.8);
      hub.x = Math.cos(mid) * hubD;
      hub.y = Math.sin(mid) * hubD;
      hub.pinned = true;
      hubs.push({ name: hub.name, hx: hub.x, hy: hub.y });
    });

    // Узлы — столбиком за правым краем парка, по имени сверху вниз, с шагом,
    // при котором ячейки не касаются. Возвращаются отдельно от офисов: их
    // положение хранится в своей таблице, а не в настройках проектов.
    //
    // Шаг — от размера узла, а не одной ячейки: шестиугольник стоит на
    // вершине, в высоту он — два своих радиуса, и при прежнем шаге в 2.4
    // ячейки узлы размером с офис легли бы друг на друга. Крупнее всего узел
    // на обзоре; вблизи он не больше (`_nodeR`), а мельче ячейки не бывает.
    //
    // Размер берём верхний, какой даёт ползунок (`NODE_MAX`), а не тот, что
    // стоит на нём сейчас. Места после сортировки сохраняются и закрепляются,
    // а ползунок потом двигают без новой сортировки: столбик, сложенный при
    // 640 с шагом 1364, при 900 уже накладывал узлы друг на друга (проверка
    // ревью 2026-09-24). Цена — при малом размере столбик реже и дальше от
    // парка: при 640 между узлами просвет почти в узел.
    const nodes = [];
    if (nodeCells.length) {
      const laid = [...this.cells.values()].filter(c => !c.is_node);
      const maxX = laid.length ? Math.max(...laid.map(c => c.tx + (c.radius || R))) : orcR;
      const s = Math.max(R, NODE_MAX, this._nodeSize);
      const step = s * 2 + R * 0.4, x = maxX + s * SQ3 / 2 + R * 2.1;
      nodeCells.forEach((cell, i) => {
        cell.tx = x;
        cell.ty = (i - (nodeCells.length - 1) / 2) * step;
        cell.pinned = true;
        nodes.push({ id: cell.id, px: cell.tx, py: cell.ty });
      });
    }

    this._needFit = true;      // показать сразу всё, что получилось
    return { offices, groups: hubs, nodes };
  }

  // --- отрисовка ---------------------------------------------------------

  _frame() {
    /*
     * Скрытую карту не рисуем.
     *
     * Круг отрисовки шёл шестьдесят раз в секунду всегда — и когда терминал
     * раскрыт во весь экран, и когда карта убрана в рабочем режиме, то есть
     * ровно тогда, когда каждый кадр нужен терминалу. За кадр здесь заливается
     * всё полотно, штрихуются строчки развёртки и обходятся все офисы со
     * связями; на экране в тысячу точек это сотни обводок впустую.
     *
     * Размер берём запомненный: наблюдатель за размером даёт скрытому
     * элементу нули, поэтому спрашивать вёрстку каждый кадр не нужно. Круг при
     * этом не рвём — карта возвращается на экран без пересборки.
     */
    if (this.w < 2 || this.h < 2 || document.hidden) {
      requestAnimationFrame(() => this._frame());
      return;
    }
    this.t += 0.03;
    const c = this.ctx;
    c.fillStyle = C.void; c.fillRect(0, 0, this.w, this.h);
    // Строчки развёртки — одним путём на все: обводка стоит дорого, а линий
    // здесь по одной на каждые четыре точки высоты, то есть сотни за кадр.
    c.globalAlpha = 0.025; c.strokeStyle = C.white; c.lineWidth = 1;
    c.beginPath();
    for (let y = (this.t * 5) % 4; y < this.h; y += 4) {
      c.moveTo(0, y); c.lineTo(this.w, y);
    }
    c.stroke();
    c.globalAlpha = 1;

    // Толщина линий в экранных пикселях: на отдалении обводка уходила в доли
    // пикселя, и ячейки не исчезали — они переставали быть видимыми.
    this.px = 1 / this.view.k;

    c.save();
    c.translate(this.view.x, this.view.y);
    c.scale(this.view.k, this.view.k);
    for (const cell of this.cells.values()) {
      cell.x += (cell.tx - cell.x) * 0.16;
      cell.y += (cell.ty - cell.y) * 0.16;
    }
    this._branches(c);
    this._busWires(c);
    this._glow(c);
    for (const hub of this.hubs) this._hub(c, hub);
    for (const cell of this.cells.values()) this._office(c, cell);
    c.restore();
    requestAnimationFrame(() => this._frame());
  }

  _branches(c) {
    const k = this.linkAlpha;
    if (k <= 0) return;                 // связи погашены совсем
    for (const hub of this.hubs) {
      c.strokeStyle = this._alpha(hub.tint, Math.min(1, 0.28 * k));
      c.lineWidth = 2.5 * this._lw();
      c.beginPath(); c.moveTo(0, 0); c.lineTo(hub.x, hub.y); c.stroke();
      for (const cell of hub.cells) {
        const live = cell.sessions?.length;
        c.strokeStyle = live
          ? `rgba(34,197,94,${Math.min(1, (0.28 + 0.18 * Math.sin(this.t * 2)) * k)})`
          : this._alpha(hub.tint, Math.min(1, 0.13 * k));
        c.lineWidth = (live ? 2 : 1.2) * this._lw();
        const dx = cell.x - hub.x, dy = cell.y - hub.y;
        const len = Math.hypot(dx, dy) || 1;
        const bend = Math.min(120, len * 0.18);
        c.beginPath();
        c.moveTo(hub.x, hub.y);
        c.quadraticCurveTo((hub.x + cell.x) / 2 - dy / len * bend,
                           (hub.y + cell.y) / 2 + dx / len * bend, cell.x, cell.y);
        c.stroke();
      }
    }
  }

  _alpha(color, a) {
    if (color.startsWith('hsl')) return color.replace('hsl', 'hsla').replace(')', ` / ${a})`);
    if (color.startsWith('#')) {
      const n = parseInt(color.slice(1), 16);
      return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
    }
    return color;
  }

  _busWires(c) {
    const byId = new Map();
    for (const cell of this.cells.values())
      for (const s of cell.sessions || []) byId.set(s.sid, cell);

    for (const link of this.busLinks) {
      const a = byId.get(link.from_addr), b = byId.get(link.to_addr);
      if (!a || !b || a === b) continue;
      const age = (Date.now() / 1000 - link.last) / 300;
      // Провод шины гаснет со временем сам; яркость связей домножается сверху,
      // но не гасит его в ноль: свежий обмен видно и на приглушённой карте.
      const alpha = Math.min(1, Math.max(0.12, 1 - age) * 0.8
                                * Math.max(0.35, this.linkAlpha));
      c.strokeStyle = `rgba(255,61,127,${alpha})`;
      c.lineWidth = 2 * this._lw();
      c.setLineDash([10, 7]);
      c.lineDashOffset = -this.t * 22;
      c.beginPath(); c.moveTo(a.x, a.y); c.lineTo(b.x, b.y); c.stroke();
      c.setLineDash([]);
      c.fillStyle = `rgba(255,61,127,${alpha})`;
      c.font = "13px 'IBM Plex Mono', monospace";
      c.textAlign = 'center';
      c.fillText(`⇄ ${link.n}`, (a.x + b.x) / 2, (a.y + b.y) / 2 - 8);
    }
  }

  /* Свечение середины: сам оркестратор рисуется как обычный офис. */
  _glow(c) {
    const pulse = 0.5 + 0.5 * Math.sin(this.t * 1.1);
    const rr = (this.cells.get(this.orcPath)?.radius || 400) * 1.2;
    const g = c.createRadialGradient(0, 0, rr * 0.3, 0, 0, rr);
    g.addColorStop(0, `rgba(255,61,127,${0.1 + pulse * 0.05})`);
    g.addColorStop(1, 'rgba(255,61,127,0)');
    c.fillStyle = g; c.beginPath(); c.arc(0, 0, rr, 0, TAU); c.fill();
  }

  _hub(c, hub) {
    const hot = this.hover?.hub === hub;
    const r = this.hubDot;
    c.beginPath(); c.arc(hub.x, hub.y, r, 0, TAU);
    c.fillStyle = C.surface; c.fill();
    c.strokeStyle = hot ? C.pink : hub.tint;
    c.lineWidth = (hot ? 2.4 : 1.5) * this._lw(); c.stroke();
    // Цифра и подпись растут вместе с кружком: иначе крупный кружок с
    // прежней мелкой надписью читался бы хуже маленького.
    const num = Math.round(r * 0.65), lab = Math.max(13, Math.round(r * 0.3));
    c.textAlign = 'center'; c.fillStyle = C.white;
    c.font = `${num}px 'Bebas Neue', Impact, sans-serif`;
    c.fillText(String(hub.count), hub.x, hub.y + num * 0.35);
    c.fillStyle = hub.tint; c.font = `${lab}px 'IBM Plex Mono', monospace`;
    c.fillText(hub.name.toUpperCase(), hub.x, hub.y + r + lab * 1.3);
  }

  // --- офис и его ячейки --------------------------------------------------

  _office(c, cell) {
    const anyLive = (cell.sessions || []).length > 0;
    const recent = !anyLive && cell.last_activity &&
      (Date.now() / 1000 - cell.last_activity) < DAY;

    if (this.lod === 0) {
      /*
       * На обзоре офис — одна крупная ячейка размером со свой сросток, а не
       * кластер из мелких. Иначе весь парк ужимается под самый широкий офис,
       * и названия превращаются в нечитаемые точки.
       */
      this._shell(c, cell, cell.cluster[0], anyLive, recent, this._farSize(cell));
      this._farLabel(c, cell, anyLive, recent, this._farSize(cell));
      return;
    }
    // Соединительные жилы внутри офиса рисуются под ячейками.
    c.strokeStyle = this._alpha(cell.tint || C.gray2, 0.35);
    c.lineWidth = 2 * this._lw();
    for (const n of cell.cluster) {
      if (!n.q && !n.r) continue;
      const p = axial(n.q, n.r);
      const src = n.kind === 'agent'
        ? cell.cluster.find(x => x.kind === 'session' && x.data?.sid === n.data.parent)
        : cell.cluster[0];
      const s = src ? axial(src.q, src.r) : { dx: 0, dy: 0 };
      c.beginPath();
      c.moveTo(cell.x + s.dx, cell.y + s.dy);
      c.lineTo(cell.x + p.dx, cell.y + p.dy);
      c.stroke();
    }
    for (const n of cell.cluster) this._node(c, cell, n, anyLive, recent);
  }

  /* Оболочка ячейки: заливка, лава, обводка, бегущий пунктир живой. */
  _shell(c, cell, node, anyLive, recent, size = R) {
    const p = axial(node.q, node.r);
    const x = cell.x + p.dx, y = cell.y + p.dy;
    const R_ = size;
    const meta = KIND[node.kind];
    const live = node.kind === 'session' ? true
      : node.kind === 'agent' ? node.data.state !== 'idle'
      : node.kind === 'office' ? anyLive : false;
    const sel = cell.path === this.selected;
    const hot = this.hover?.cell === cell && this.hover?.node === node;

    if (live) { c.shadowColor = 'rgba(34,197,94,.26)'; c.shadowBlur = 40; }
    hexPath(c, x, y, R_);
    c.fillStyle = this.lod === 0 ? C.layer : C.deep;
    c.fill();
    c.shadowBlur = 0;

    /*
     * Лава: офис, который трогали за сутки, но сейчас он молчит. Держится
     * полупрозрачной — активную ячейку перебивать не должна, иначе теряется
     * различие «работает сейчас» и «работал сегодня».
     */
    if (recent && node.kind === 'office') {
      const age = (Date.now() / 1000 - cell.last_activity) / DAY;
      const heat = 0.16 * (1 - age) + 0.05;
      c.save();
      hexPath(c, x, y, R_); c.clip();
      const seed = (cell.tx * 0.013) % TAU;
      for (let i = 0; i < 3; i++) {
        const ph = this.t * 0.28 + seed + i * 2.1;
        const bx = x + Math.cos(ph) * R_ * 0.42;
        const by = y + Math.sin(ph * 0.83 + i) * R_ * 0.36;
        const g = c.createRadialGradient(bx, by, 0, bx, by, R_ * 0.72);
        g.addColorStop(0, `hsla(${18 + i * 9 + 8 * Math.sin(ph)} 92% 55% / ${heat})`);
        g.addColorStop(1, 'hsla(12 90% 40% / 0)');
        c.fillStyle = g;
        c.fillRect(x - R_, y - R_, R_ * 2, R_ * 2);
      }
      c.restore();
    }

    hexPath(c, x, y, R_);
    c.strokeStyle = sel && node.kind === 'office' ? C.pink
      : hot ? 'rgba(255,61,127,.55)'
      : live ? 'rgba(34,197,94,.5)'
      : recent && node.kind === 'office' ? 'rgba(249,115,22,.34)'
      : node.kind === 'office' ? C.border : this._alpha(meta.color, 0.22);
    c.lineWidth = (sel ? 2.2 : live ? 1.8 : 1.1) * this._lw();
    c.stroke();

    if (live && (node.kind === 'session' || node.kind === 'office')) {
      c.setLineDash([14, 10]);
      c.lineDashOffset = -this.t * 26;
      hexPath(c, x, y, R_ + 8);
      c.strokeStyle = `rgba(34,197,94,${0.32 + 0.18 * Math.sin(this.t * 2)})`;
      c.lineWidth = 2 * this._lw();
      c.stroke();
      c.setLineDash([]);
    }
    return { x, y };
  }

  /*
   * Подпись на обзоре. Размер считается от ячейки, которую тут рисуют, а не
   * от одиночного гекса: офис на дальнем зуме занимает весь свой сросток,
   * и мерка по маленькой ячейке превращала название в точку.
   */
  _farLabel(c, cell, anyLive, recent, size = R) {
    const big = Math.max(size * 0.16, Math.min(size * 0.3, 34 * this.px));
    c.textAlign = 'center';
    c.fillStyle = anyLive ? C.white : recent ? '#f97316' : C.gray;
    c.font = `${big}px 'Bebas Neue', Impact, sans-serif`;
    c.fillText(fitText(c, (cell.space?.label || cell.name).toUpperCase(), size * 1.4),
               cell.x, cell.y + big * 0.2);
    const sub = Math.max(big * 0.34, Math.min(size * 0.12, 14 * this.px));
    c.font = `${sub}px 'IBM Plex Mono', monospace`;
    if (cell.is_node) {
      // У узла нет сессий — на обзоре под именем его состояние, не «0 СЕССИЙ».
      const online = cell.online && cell.status === 'online';
      c.fillStyle = online ? (AVAIL_COLOR[cell.avail] || C.gray) : C.gray2;
      c.fillText(online ? (AVAIL_WORD[cell.avail] || String(cell.avail).toUpperCase()) : 'НЕ НА СВЯЗИ',
                 cell.x, cell.y + big * 0.2 + sub * 1.9);
      return;
    }
    const n = cell.sessions?.length || 0;
    c.fillStyle = n ? C.live : C.gray2;
    c.fillText(n ? `${n} В РАБОТЕ` : `${cell.sessions_total || 0} СЕССИЙ`,
               cell.x, cell.y + big * 0.2 + sub * 1.9);
  }

  _node(c, cell, node, anyLive, recent) {
    /*
     * Узел вблизи крупнее ячейки (`_nodeR`). Оболочка рисуется в его размер
     * напрямую — чтобы обводка осталась в экранный пиксель, — а содержимое
     * той же разметкой, что у ячейки радиуса R, увеличенной целиком вокруг
     * середины: так текст и полоски остаются внутри шестиугольника при любом
     * размере, и считать отдельную раскладку для узла не нужно.
     */
    const s = node.kind === 'node' ? this._nodeR() : R;
    const { x, y } = this._shell(c, cell, node, anyLive, recent, s);
    if (s !== R) {
      c.save();
      c.translate(x, y); c.scale(s / R, s / R); c.translate(-x, -y);
    }
    this._content(c, cell, node, x, y);
    if (s !== R) c.restore();
  }

  _content(c, cell, node, x, y) {
    const meta = KIND[node.kind];
    c.textAlign = 'center';

    // Шапка одинакова у всех: кикер сверху, заголовок под ним. У сессии к
    // кикеру добавлена её роль — чем она в проекте занята.
    const role = node.data?.role;
    const kicker = (node.kind === 'custom' ? (node.data.kicker || meta.kicker) : meta.kicker)
      + (role ? ' · ' + role : '');
    c.fillStyle = this._alpha(node.data?.color || meta.color, 0.8);
    c.font = "12px 'IBM Plex Mono', monospace";
    c.fillText(fitText(c, '// ' + kicker.toUpperCase(), inner(-R * 0.66) * 2),
               x, y - R * 0.66);

    const body = { c, x, y, cell, node, meta };
    if (node.kind === 'office') this._bodyOffice(body);
    else if (node.kind === 'tasks') this._bodyTasks(body);
    else if (node.kind === 'store') this._bodyStore(body);
    else if (node.kind === 'journal') this._bodyJournal(body);
    else if (node.kind === 'memory') this._bodyMemory(body);
    else if (node.kind === 'facts') this._bodyFacts(body);
    else if (node.kind === 'spend') this._bodySpend(body);
    else if (node.kind === 'session') this._bodySession(body);
    else if (node.kind === 'agent') this._bodyAgent(body);
    else if (node.kind === 'launch') this._bodyLaunch(body);
    else if (node.kind === 'custom') this._bodyCustom(body);
    else if (node.kind === 'node') this._bodyNode(body);
  }

  /*
   * Ячейка узла: имя, слово состояния, три полоски и очко. Полоски — про
   * «сколько свободно», а не «сколько занято»: планировщику и глазу важен
   * остаток.
   */
  _bodyNode({ c, x, y, cell }) {
    const online = cell.online && cell.status === 'online';
    const color = online ? (AVAIL_COLOR[cell.avail] || C.gray) : C.gray2;
    this._title(c, x, y, String(cell.name).toUpperCase(), 34, color, -R * 0.34);
    c.fillStyle = color; c.font = "12px 'IBM Plex Mono', monospace";
    c.fillText(online ? (AVAIL_WORD[cell.avail] || String(cell.avail).toUpperCase()) : 'НЕ НА СВЯЗИ', x, y - R * 0.16);
    if (this.lod < 2) return;
    const inv = cell.inventory || {}, load = cell.load || {};
    const bars = [
      ['CPU', 1 - (load.cpu_pct || 0) / 100],
      ['ОЗУ', inv.mem_total_mb ? (load.mem_free_mb || 0) / inv.mem_total_mb : 0],
    ];
    if (load.battery_pct != null) bars.push(['БАТ', load.battery_pct / 100]);
    bars.forEach(([label, share], i) => {
      const dy = i * 22, w = inner(dy) * 0.9;
      c.textAlign = 'left'; c.fillStyle = C.gray;
      c.fillText(label, x - w, y + dy);
      const bx = x - w + 42, bw = w * 2 - 42;
      c.fillStyle = 'rgba(255,255,255,.08)'; c.fillRect(bx, y + dy - 8, bw, 6);
      c.fillStyle = color; c.fillRect(bx, y + dy - 8, bw * Math.max(0, Math.min(1, share)), 6);
    });
    c.textAlign = 'center';
    c.fillStyle = cell.bench ? C.white : C.gray2; c.font = "13px 'IBM Plex Mono', monospace";
    c.fillText(cell.bench ? `ОЧКО ${Math.round(cell.bench.score)}` : 'ОЧКА НЕТ', x, y + R * 0.5);
    if ((cell.jobs || []).length) {
      c.fillStyle = C.yellow; c.font = "11px 'IBM Plex Mono', monospace";
      c.fillText(`ЗАДАЧ ${cell.jobs.length}`, x, y + R * 0.62);
      c.fillText(fitText(c, cell.jobs[0].name.toUpperCase(), R), x, y + R * 0.72);
    }
  }

  /* Заголовок ячейки: имя крупно, под ним строка состояния. */
  _title(c, x, y, text, size, color, dy = -R * 0.42) {
    c.fillStyle = color;
    c.font = `${size}px 'Bebas Neue', Impact, sans-serif`;
    c.fillText(fitText(c, text, inner(dy - size * 0.7) * 2), x, y + dy);
  }

  /*
   * Абзац по середине ячейки: строки вниз от `top` с шагом `step`, не больше
   * `n`. Возвращает, где кончился. Шрифт и цвет ставит вызывающий.
   *
   * Каждая строка переносится по ширине шестиугольника на СВОЕЙ высоте, по
   * верху и низу букв. Он сужается к вершинам, и строки, перенесённые по
   * ширине первой, вылезали за край — сперва у субагентов, потом у своих
   * ячеек оркестратора, где абзац стоит под списками, у самой нижней вершины.
   * Строки, где до грани меньше `PARA_MIN`, не рисуются: там не уместится и
   * пары слов, и обрубок в три буквы читается хуже многоточия в последней
   * уместившейся.
   */
  _para(c, text, x, y, top, step, n) {
    const width = dy => Math.min(inner(dy - 10), inner(dy + 6)) * 2;
    const at = i => width(top + i * step);
    let fit = 0;
    while (fit < n && at(fit) >= PARA_MIN) fit++;
    if (!fit) return top;
    const lines = wrapText(c, text, at, fit);
    lines.forEach((l, i) => c.fillText(fitText(c, l, at(i)), x, y + top + i * step));
    return top + lines.length * step;
  }

  /* Строки-пары «подпись — значение», выровненные по краям средней полосы. */
  _rows(c, x, y, rows, startDy, step = 26) {
    c.font = "13px 'IBM Plex Mono', monospace";
    rows.forEach((r, i) => {
      const dy = startDy + i * step;
      const w = inner(dy);
      c.textAlign = 'left';
      c.fillStyle = C.gray;
      c.fillText(fitText(c, r[0], w), x - w, y + dy);
      c.textAlign = 'right';
      c.fillStyle = r[2] || C.white;
      c.fillText(fitText(c, String(r[1]), w * 0.9), x + w, y + dy);
    });
    c.textAlign = 'center';
  }

  _bodyOffice({ c, x, y, cell }) {
    const live = (cell.sessions || []).length;
    const busy = (cell.sessions || []).some(s => s.status === 'busy');
    const status = live
      ? (busy ? 'РАБОТАЕТ' : 'ОЖИДАЕТ РАБОТЫ')
      : (cell.last_activity && Date.now() / 1000 - cell.last_activity < DAY
        ? 'СЕГОДНЯ РАБОТАЛ' : 'ТИШИНА');
    const color = live ? (busy ? C.live : C.yellow) : C.gray2;

    this._title(c, x, y, (cell.space?.label || cell.name).toUpperCase(), 40, C.white, -R * 0.4);
    c.fillStyle = C.gray2; c.font = "11px 'IBM Plex Mono', monospace";
    c.fillText(fitText(c, cell.path, inner(-R * 0.22) * 2), x, y - R * 0.22);

    c.fillStyle = color; c.font = "15px 'IBM Plex Mono', monospace";
    c.fillText(status, x, y - R * 0.05);

    if (this.lod < 2) return;
    if (cell.is_orchestrator) {
      // Оркестратору вместо штата важнее картина парка: он ведёт его целиком.
      const others = [...this.cells.values()].filter(o => !o.is_orchestrator);
      const inWork = others.filter(o => o.sessions?.length).length;
      const agents = others.reduce((s, o) =>
        s + (o.sessions || []).reduce((n, y) => n + (y.subagents?.length || 0), 0), 0);
      const open = others.reduce((s, o) =>
        s + (o.tasks || []).filter(t => t.status !== 'done').length, 0);
      this._rows(c, x, y, [
        ['офисов в парке', others.length],
        ['в работе', inWork, inWork ? C.live : C.gray2],
        ['субагентов', agents, agents ? C.agent : C.gray2],
        ['задач открыто', open, open ? C.yellow : C.gray2],
        ['штат', (cell.staff || []).length],
      ], R * 0.14, 24);
      return;
    }
    const staff = cell.staff || [];
    c.font = "12px 'IBM Plex Mono', monospace";
    if (!staff.length) {
      c.fillStyle = C.gray2;
      c.fillText('штат не описан', x, y + R * 0.2);
    } else {
      staff.slice(0, 4).forEach((s, i) => {
        const dy = R * 0.16 + i * 22;
        const w = inner(dy);
        c.textAlign = 'left'; c.fillStyle = C.agent;
        c.fillText(fitText(c, s.name, w * 0.55), x - w, y + dy);
        c.textAlign = 'right'; c.fillStyle = C.gray;
        c.fillText(fitText(c, s.role, w * 1.2), x + w, y + dy);
      });
      c.textAlign = 'center';
      if (staff.length > 4) {
        c.fillStyle = C.gray2;
        c.fillText(`ещё ${staff.length - 4}`, x, y + R * 0.16 + 4 * 22);
      }
    }
    if (cell.grp) {
      c.fillStyle = this._alpha(cell.tint || C.gray, 0.9);
      c.font = "11px 'IBM Plex Mono', monospace";
      c.fillText(fitText(c, cell.grp.toUpperCase(), inner(R * 0.62) * 2), x, y + R * 0.62);
    }
  }

  _bodyTasks({ c, x, y, cell }) {
    const all = cell.tasks || [];
    const open = all.filter(t => t.status !== 'done');
    this._title(c, x, y, String(open.length), 46, open.length ? C.yellow : C.gray2, -R * 0.34);
    c.fillStyle = C.gray; c.font = "12px 'IBM Plex Mono', monospace";
    c.fillText(`В РАБОТЕ · ВСЕГО ${all.length}`, x, y - R * 0.16);
    if (this.lod < 2) return;
    c.font = "12px 'IBM Plex Mono', monospace";
    const show = [...open, ...all.filter(t => t.status === 'done')].slice(0, 5);
    show.forEach((t, i) => {
      const dy = R * 0.02 + i * 22;
      const w = inner(dy);
      const done = t.status === 'done';
      c.textAlign = 'left';
      c.fillStyle = done ? C.gray2 : C.white;
      c.fillText(fitText(c, (done ? '◼ ' : '◻ ') + t.title, w * 2), x - w, y + dy);
    });
    c.textAlign = 'center';
    if (!all.length) { c.fillStyle = C.gray2; c.fillText('задач нет', x, y + R * 0.1); }
  }

  _bodyStore({ c, x, y, cell }) {
    const docs = cell.knowledge || [];
    const act = docs.reduce((s, d) => s + (d.size || 0), 0);
    const ar = cell.archive || {};
    this._title(c, x, y, String(docs.length), 46, docs.length ? C.store : C.gray2, -R * 0.34);
    c.fillStyle = C.gray; c.font = "12px 'IBM Plex Mono', monospace";
    c.fillText('РАЗДЕЛОВ', x, y - R * 0.16);
    if (this.lod < 2) return;
    this._rows(c, x, y, [
      ['активные', kb(act), C.store],
      ['в архиве', `${ar.count || 0} · ${kb(ar.packed || 0)}`, C.archive],
      // Доля с десятыми: при сжатии в триста раз округление до целых
      // показывало «−100%», будто файлы исчезли без остатка.
      ['сжатие', ar.size ? `−${((ar.ratio || 0) * 100).toFixed(1)}%` : '—', C.gray],
      ['сэкономлено', kb(ar.saved || 0), C.gray],
    ], R * 0.02);
  }

  _bodyJournal({ c, x, y, cell }) {
    const rows = cell.journal || [];
    const bytes = rows.reduce((s, r) => s + (r.size || 0), 0);
    this._title(c, x, y, String(rows.length), 46, rows.length ? C.archive : C.gray2, -R * 0.34);
    c.fillStyle = C.gray; c.font = "12px 'IBM Plex Mono', monospace";
    c.fillText(`ЗАПИСЕЙ · ${kb(bytes)}`, x, y - R * 0.16);
    if (this.lod < 2) return;
    c.font = "12px 'IBM Plex Mono', monospace";
    const running = runningIn(cell);
    rows.slice(0, 5).forEach((r, i) => {
      const dy = R * 0.02 + i * 22;
      const w = inner(dy);
      const on = running(r);
      c.textAlign = 'left';
      c.fillStyle = on ? C.live : C.gray;
      c.fillText((on ? '◉ ' : '◻ ') + r.id, x - w, y + dy);
      c.textAlign = 'right';
      c.fillStyle = C.gray2;
      c.fillText(kb(r.size), x + w, y + dy);
    });
    c.textAlign = 'center';
  }

  /*
   * Память каталога: она общая на все сессии проекта и подтягивается в
   * каждую. Её объём — постоянная надбавка к резидентному контексту, а
   * значит к счёту, поэтому она вынесена отдельной ячейкой, а не спрятана
   * в хранилище знаний.
   */
  _bodyMemory({ c, x, y, cell }) {
    const m = cell.memory || {};
    const col = '#f97316';
    this._title(c, x, y, String(m.count || 0), 46, m.count ? col : C.gray2, -R * 0.34);
    c.fillStyle = C.gray; c.font = "12px 'IBM Plex Mono', monospace";
    c.fillText(`ЗАПИСЕЙ · ${kb(m.bytes || 0)}`, x, y - R * 0.16);
    if (this.lod < 2) return;
    const t = m.types || {};
    this._rows(c, x, y, [
      ['оглавление', `${m.index_lines || 0} строк · ${kb(m.index_bytes || 0)}`],
      ['о пользователе', t.user || 0, t.user ? col : C.gray2],
      ['правила работы', t.feedback || 0, t.feedback ? col : C.gray2],
      ['о проекте', t.project || 0, t.project ? col : C.gray2],
      ['ссылки', t.reference || 0, t.reference ? col : C.gray2],
    ], R * 0.02, 22);
  }

  /* Факты о папке: вес, файлы, свежесть правок, тёплые пути. */
  _bodyFacts({ c, x, y, cell }) {
    const f = cell.facts, col = '#94a3b8';
    if (!f) {
      this._title(c, x, y, '…', 46, C.gray2, -R * 0.34);
      c.fillStyle = C.gray; c.font = "12px 'IBM Plex Mono', monospace";
      c.fillText('СЧИТАЕТСЯ', x, y - R * 0.16);
      return;
    }
    this._title(c, x, y, size(f.байт) + (f.неполный ? '+' : ''), 40, col, -R * 0.34);
    c.fillStyle = C.gray; c.font = "12px 'IBM Plex Mono', monospace";
    c.fillText(fitText(c, `ФАЙЛОВ ${num(f.файлов)} · ПАПОК ${num(f.папок)}`, inner(-R * 0.16 - 8) * 2),
               x, y - R * 0.16);
    if (this.lod < 2) return;
    const age = f.последняя_правка ? ago(f.последняя_правка) : '—';
    this._rows(c, x, y, [
      ['правка', age, f.последняя_правка && Date.now() / 1000 - f.последняя_правка < DAY ? C.live : C.gray],
      ['за сутки', `${f.за_сутки || 0} файлов`, f.за_сутки ? C.white : C.gray2],
      ['тёплых путей', f.тёплых_путей || 0, f.тёплых_путей ? '#f97316' : C.gray2],
    ], R * 0.06, 24);
  }

  /* Расход проекта: токены и во что это обошлось бы по ценам API. */
  _bodySpend({ c, x, y, cell }) {
    const s = cell.spend, col = '#f59e0b';
    if (!s) {
      this._title(c, x, y, '…', 46, C.gray2, -R * 0.34);
      c.fillStyle = C.gray; c.font = "12px 'IBM Plex Mono', monospace";
      c.fillText('СЧИТАЕТСЯ', x, y - R * 0.16);
      return;
    }
    this._title(c, x, y, tok(s.токенов), 40, s.токенов ? col : C.gray2, -R * 0.34);
    c.fillStyle = C.gray; c.font = "12px 'IBM Plex Mono', monospace";
    c.fillText(fitText(c, `ТОКЕНОВ · ≈$${money(s.доллары)} ПО API`, inner(-R * 0.16 - 8) * 2),
               x, y - R * 0.16);
    if (this.lod < 2) return;
    this._rows(c, x, y, [
      ['сутки', `${tok(s.сутки)} · $${money(s.доллары_сутки)}`, s.сутки ? C.white : C.gray2],
      ['неделя', `${tok(s.неделя)} · $${money(s.доллары_неделя)}`, s.неделя ? C.white : C.gray2],
      ['кэш', s.попадание_кэша != null ? s.попадание_кэша + '%' : '—', C.store],
    ], R * 0.06, 24);
  }

  /* Своя ячейка офиса: набор блоков ограничен, содержимое — за моделью. */
  _bodyCustom({ c, x, y, node }) {
    const d = node.data, col = d.color || C.pink;
    this._title(c, x, y, (d.title || d.id).toUpperCase(), 30, col, -R * 0.36);
    if (this.lod < 2) return;
    let dy = -R * 0.14;
    for (const b of d.blocks || []) {
      if (b.label) {
        c.fillStyle = C.gray2; c.font = "10px 'IBM Plex Mono', monospace";
        c.textAlign = 'center';
        c.fillText(fitText(c, b.label.toUpperCase(), inner(dy) * 2), x, y + dy);
        dy += 18;
      }
      if (b.type === 'rows') {
        this._rows(c, x, y, b.rows.map(r => [r[0], r[1]]), dy, 21);
        dy += b.rows.length * 21 + 8;
      } else if (b.type === 'list') {
        c.font = "12px 'IBM Plex Mono', monospace";
        for (const it of b.items) {
          const w = inner(dy);
          c.textAlign = 'left'; c.fillStyle = C.white;
          c.fillText(fitText(c, '◻ ' + it, w * 2), x - w, y + dy);
          dy += 20;
        }
        c.textAlign = 'center';
        dy += 6;
      } else if (b.type === 'gauge') {
        const w = inner(dy + 8) * 0.78, h = 7;
        c.fillStyle = 'rgba(255,255,255,.08)';
        c.fillRect(x - w, y + dy, w * 2, h);
        c.fillStyle = col;
        c.fillRect(x - w, y + dy, w * 2 * (b.value / 100), h);
        c.textAlign = 'right'; c.fillStyle = C.gray;
        c.font = "11px 'IBM Plex Mono', monospace";
        c.fillText(`${Math.round(b.value)}%`, x + w, y + dy - 5);
        c.textAlign = 'center';
        dy += 24;
      } else {
        c.font = "12px 'IBM Plex Mono', monospace";
        c.fillStyle = C.gray;
        c.textAlign = 'center';
        dy = this._para(c, b.text, x, y, dy, 18, 4) + 6;
      }
    }
  }

  _bodySession({ c, x, y, node }) {
    const d = node.data, s = d.stats || {};
    const st = STATE[SESSION_STATE[d.status] || 'idle'];
    this._title(c, x, y, (d.name || d.sid.slice(0, 8)).toUpperCase(), 30, C.white, -R * 0.4);

    c.fillStyle = st.color; c.font = "15px 'IBM Plex Mono', monospace";
    c.fillText(fitText(c, st.full, inner(-R * 0.22 - 11) * 2), x, y - R * 0.22);
    c.fillStyle = d.managed ? C.pink : C.gray2;
    c.font = "11px 'IBM Plex Mono', monospace";
    c.fillText(fitText(c, d.managed ? 'УПРАВЛЯЕМАЯ · ЕСТЬ ТЕРМИНАЛ' : 'НАБЛЮДАЕМАЯ · ТОЛЬКО ЧТЕНИЕ',
                       inner(-R * 0.06 - 8) * 2), x, y - R * 0.06);

    if (this.lod < 2) return;
    const ctxPct = d.ctx_pct != null ? d.ctx_pct
      : (d.ctx_size ? (s.ctx_tokens / d.ctx_size) * 100 : null);
    this._rows(c, x, y, [
      ['контекст', tok(s.ctx_tokens) + (ctxPct != null ? ` · ${Math.round(ctxPct)}%` : ''),
        ctxPct >= 80 ? C.red : C.white],
      ['файлов', s.files_read || 0],
      ['вызовов', s.tool_calls || 0],
      ['ходов', s.turns || 0],
      ['субагентов', (d.subagents || []).length,
        (d.subagents || []).length ? C.agent : C.gray2],
    ], R * 0.06, 22);

    if (ctxPct != null) {
      /*
       * Полоса контекста. Стоит там, где гекс ещё широк, и не во всю
       * доступную ширину: у самой грани она читалась как обрезанная.
       */
      const dy = R * 0.56, h = 7;
      const w = inner(dy + h) * 0.78;
      c.fillStyle = 'rgba(255,255,255,.08)';
      c.fillRect(x - w, y + dy, w * 2, h);
      c.fillStyle = ctxPct >= 80 ? C.red : ctxPct >= 50 ? C.yellow : C.live;
      c.fillRect(x - w, y + dy, w * 2 * Math.min(1, ctxPct / 100), h);
    }
  }

  _bodyAgent({ c, x, y, node }) {
    const d = node.data;
    const st = STATE[d.state || 'idle'];
    this._title(c, x, y, d.id.toUpperCase(), 26, C.agent, -R * 0.36);
    c.fillStyle = st.color; c.font = "14px 'IBM Plex Mono', monospace";
    c.fillText(fitText(c, st.full, inner(-R * 0.18 - 10) * 2), x, y - R * 0.18);
    if (this.lod < 2) return;
    c.font = "12px 'IBM Plex Mono', monospace";
    c.fillStyle = C.gray;
    this._para(c, d.task || 'задача не прочитана', x, y, R * 0.02, 20, 4);
    c.fillStyle = C.gray2;
    c.fillText(fitText(c, kb(d.size), inner(R * 0.56 + 6) * 2), x, y + R * 0.56);
  }

  /*
   * Запуск сессий. Постоянная ячейка офиса, а не заглушка на месте пустого
   * места: запускать чаще всего нужно как раз там, где уже кто-то работает,
   * а прежняя заглушка в этот момент исчезала. Возобновления здесь нет —
   * оно живёт в архиве, где лежат сами записи.
   */
  _bodyLaunch({ c, x, y, cell }) {
    const eng = Object.entries(this.launchers || {});
    const busy = (cell.sessions || []).length;
    this._title(c, x, y, 'ЗАПУСК', 34, C.pink, -R * 0.34);
    c.fillStyle = C.gray; c.font = "12px 'IBM Plex Mono', monospace";
    c.fillText(busy ? `СЕЙЧАС РАБОТАЕТ ${busy}` : 'СЕССИЙ НЕТ', x, y - R * 0.16);

    if (this.lod < 2) return;
    if (!eng.length) {
      c.fillStyle = C.gray2;
      c.fillText('движки не настроены', x, y + R * 0.1);
      return;
    }
    // Показываем ровно то, чем сессия поднимется: имя набора и его ключи.
    // Режим разрешений виден до запуска, а не выясняется после него.
    c.font = "12px 'IBM Plex Mono', monospace";
    eng.slice(0, 4).forEach(([name, cfg], i) => {
      const dy = R * 0.0 + i * 24;
      const w = inner(dy);
      c.textAlign = 'left'; c.fillStyle = C.pink;
      c.fillText(fitText(c, '▶ ' + name, w * 0.9), x - w, y + dy);
      c.textAlign = 'right'; c.fillStyle = C.gray2;
      c.fillText(fitText(c, (cfg.args || []).join(' ') || 'без ключей', w * 1.1),
                 x + w, y + dy);
    });
    c.textAlign = 'center';
    c.fillStyle = C.gray2; c.font = "11px 'IBM Plex Mono', monospace";
    c.fillText('КЛИК — НОВАЯ ИЛИ ПРОДОЛЖИТЬ', x, y + R * 0.56);
  }
}
