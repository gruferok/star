/*
 * Кнопки KILLER на верхней полосе карты (docs/killer.md).
 *
 * Три режима выжимки подписки, переключатель отжима роутера, стоп-кран и
 * переход в окно настроек. Состояние берётся из лёгкой ручки
 * GET /api/killer/status раз в несколько секунд; щелчок по режиму —
 * вкл/выкл (включение с подтверждением: режим тратит подписку).
 *
 * Панель, поднятая до появления ручек, отвечает 404 — это не поломка, а
 * «ещё не перезапущена»: кнопки серые, подсказка говорит, когда оживут.
 * Движок — сухой прогон (этап B): включённый режим «взведён», а что петля
 * сделала бы — строка в подсказке; тратить подписку начнёт этап C.
 */
const TOKEN = new URLSearchParams(location.search).get('token') || '';
const q = (p) => p + (p.includes('?') ? '&' : '?') + 'token=' + encodeURIComponent(TOKEN);
const api = (p, o = {}) => fetch(q(p),
  { headers: { 'Content-Type': 'application/json' }, ...o });

const box = document.getElementById('kl');
const ПЕРИОД = 5000;
const НЕТ_РУЧЕК = 'после перезапуска панели: у этой панели ручек KILLER ещё нет';
const КЛАСС = { 'выкл': '', 'взведён': 'armed', 'работает': 'run', 'резерв': 'reserve' };
let снимок = null;        // последний ответ /api/killer/status
let занят = false;        // пока идёт запись, опрос не перерисовывает кнопки

function левое(сек) {
  if (сек == null) return '';
  const ч = Math.floor(сек / 3600), м = Math.floor((сек % 3600) / 60);
  return ч >= 24 ? `${Math.floor(ч / 24)} д ${ч % 24} ч` : `${ч}:${String(м).padStart(2, '0')}`;
}

function строкаЛимитов(lim) {
  if (!lim) return '';
  const части = [];
  for (const [к, имя] of [['5h', '5ч'], ['7d', '7д']]) {
    const л = lim[к];
    if (л && typeof л.pct === 'number') части.push(`${имя} ${Math.round(л.pct)} %` +
      (л.left_sec != null ? ` (сброс через ${левое(л.left_sec)})` : ''));
  }
  return части.join(' · ');
}

function доступКоротко(р) {
  const a = р.access || {};
  if (р.access_empty) return 'доступ пуст — режим никуда не пойдёт';
  return `доступ: проектов ${a.projects || 0}, групп ${a.groups || 0}` +
    (a.exclude ? `, исключений ${a.exclude}` : '');
}

function нетРучек() {
  снимок = null;
  box.classList.add('na');
  box.title = НЕТ_РУЧЕК;
  for (const b of box.querySelectorAll('button, a')) {
    b.classList.remove('armed', 'run', 'reserve', 'empty', 'hot');
    b.title = НЕТ_РУЧЕК;
  }
}

function нарисовать(s) {
  снимок = s;
  box.classList.remove('na');
  box.title = '';
  const лимиты = строкаЛимитов(s.limits);
  for (const b of box.querySelectorAll('.kl-m')) {
    const р = s.modes?.[b.dataset.mode];
    if (!р) { b.title = НЕТ_РУЧЕК; continue; }
    b.classList.remove('armed', 'run', 'reserve', 'empty');
    const к = КЛАСС[р.state];
    if (к) b.classList.add(к);
    if (р.enabled && р.access_empty) b.classList.add('empty');
    // Этап B: что сказала бы петля о режиме (сухой прогон) и строка движка.
    const реш = р['решение'];
    b.title = `${р.name} — ${р.state}\n${р.about}\n${доступКоротко(р)}` +
      (р.enabled && !s.engine ? `\nдвижок: ${s['движок']}` : '') +
      (р.enabled && реш ? `\nпетля: ${реш['состояние']} — ${реш['причина']}` : '') +
      (р.enabled && s['строка'] ? `\n${s['строка']}` : '') +
      (лимиты ? `\n${лимиты}` : '') +
      `\nщелчок — ${р.enabled ? 'выключить (мягко)' : 'включить'} · ⚙ — настройки`;
  }
  const взведено = (s.armed || []).length;
  const стоп = document.getElementById('kl-stop');
  стоп.classList.toggle('hot', взведено > 0);
  стоп.title = взведено
    ? `стоп-кран: выключить сразу все режимы (взведено: ${s.armed.map(m => s.modes[m].short).join(', ')})`
    : 'стоп-кран: выключить все режимы KILLER сразу (сейчас ни один не взведён)';
  document.getElementById('kl-gear').title =
    `настройки режимов KILLER: триггеры, резерв недели, потолок, модель, доступ\nдвижок: ${s['движок']}`;
}

async function опрос() {
  if (занят) return;
  try {
    const r = await api('/api/killer/status');
    if (!r.ok) return нетРучек();
    нарисовать(await r.json());
  } catch {
    нетРучек();
  }
}

async function записать(mode, enabled) {
  занят = true;
  try {
    const r = await api(`/api/killer/modes/${mode}`,
      { method: 'POST', body: JSON.stringify({ enabled }) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) {
      alert(`KILLER: не записано — ${d.detail || r.status}`);
    } else if (d['предупреждения']?.length) {
      alert(`KILLER: ${d['предупреждения'].join('\n')}`);
    }
  } catch (e) {
    alert(`KILLER: панель не ответила — ${e}`);
  } finally {
    занят = false;
    await опрос();
  }
}

box.addEventListener('click', async (e) => {
  const b = e.target.closest('button');
  if (!b || !box.contains(b)) return;
  if (!снимок) { alert(НЕТ_РУЧЕК); return; }
  if (b.id === 'kl-stop') {
    // Стоп-кран без вопросов: он безопасен в любую сторону, а медлить с ним
    // незачем.
    занят = true;
    try {
      const r = await api('/api/killer/stop', { method: 'POST' });
      if (!r.ok) alert(`KILLER: стоп-кран не сработал — ${r.status}`);
    } catch (err) {
      alert(`KILLER: панель не ответила — ${err}`);
    } finally {
      занят = false;
      await опрос();
    }
    return;
  }
  const mode = b.dataset.mode;
  const р = снимок.modes?.[mode];
  if (!р) return;
  if (р.enabled) return записать(mode, false);
  const трата = mode === 'router'
    ? 'Режим будет тратить суточные квоты моделей роутера (не подписку Claude).'
    : 'Режим будет тратить подписку Claude (окно 5 ч и неделю).';
  const пусто = р.access_empty
    ? '\n\nДоступ пуст — режим никуда не пойдёт. Назначить проекты и группы: ⚙.' : '';
  const движок = снимок.engine ? '' : `\n\nДвижок: ${снимок['движок']}.`;
  if (confirm(`Включить ${р.name}?\n\n${р.about}\n\n${трата}${пусто}${движок}`))
    записать(mode, true);
});

document.getElementById('kl-gear').addEventListener('click', (e) => {
  if (!снимок) { e.preventDefault(); alert(НЕТ_РУЧЕК); }
});
document.getElementById('kl-gear').href = '/killer?token=' + encodeURIComponent(TOKEN);

опрос();
setInterval(опрос, ПЕРИОД);
