# -*- coding: utf-8 -*-
"""
Факты о проекте и его расход: что лежит в папке и куда в ней ходят модели.

Две ячейки офиса стоят на этих данных.

* **Факты** — папка проекта как она есть: вес, файлы, папки, типы, крупные,
  что менялось последним. И тепловая карта: какие файлы и папки модели читают
  и правят (по вызовам инструментов в транскриптах), а какие холодные.
* **Расход** — токены проекта по всем его транскриптам: вход, выход, чтение и
  запись кэша, по моделям и движкам, и поминутный ряд для карты активности
  по дням, часам и минутам.

Почему отдельным процессом. Транскриптов сотни мегабайт (690 МБ у claude
на 2026-09-23), папки — до гигабайтов и сотен тысяч файлов. Разбор JSON и
обход диска держат GIL, а в процессе панели тот же GIL нужен терминалам и
снимку состояния. Поэтому считает обходчик (`python app/facts.py --worker`),
который панель поднимает сама. Он пишет готовое в `.cache/facts/`, а панель
только читает. Обходчик следит за родителем и уходит вместе с ним.

Почему инкрементально и с диском. Транскрипты растут дописыванием: у файла
помним смещение и id последнего учтённого ответа, и при следующем круге
разбираем только дописанное. Состояние лежит на диске, поэтому перезапуск
панели не начинает разбор заново.

Считаем `usage` один раз на `message.id`: Claude Code пишет каждый блок
ответа отдельной строкой с тем же `usage`. Замерено 2026-09-23: 343 строки на
151 ответ, без этого расход завышался в 2.3 раза.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import engines  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
КЭШ = ROOT / ".cache" / "facts"

# Обход папки: сколько записей и секунд не больше. Дальше — «неполный», и так
# и сказано в ячейке: вес окажется оценкой снизу.
ПРЕДЕЛ_ЗАПИСЕЙ = 400_000
ПРЕДЕЛ_СЕКУНД = 90.0
# Свежесть обхода папки: чаще незачем, диск не меняется так быстро, как хочется.
ПАПКА_КАЖДЫЕ = 30 * 60.0
# Папок с агрегатами держим не больше (node_modules даёт десятки тысяч).
ПРЕДЕЛ_ПАПОК = 60_000

# Инструменты, которые читают, и которые правят. По ним — тепловая карта.
ЧТЕНИЕ = {"Read", "Grep", "Glob", "LS", "NotebookRead", "View"}
ПРАВКА = {"Edit", "Write", "MultiEdit", "NotebookEdit", "Create", "Replace"}

# Сколько стоило бы по ценам API, $ за миллион токенов: (вход, выход, чтение
# кэша). Снимок справочника Claude API (кэш справочника 2026-06-24). Запись
# кэша — надбавка ко входу: 1.25× за ведро на 5 минут, 2× за часовое.
# Порядок важен: сверяется подстрока, «opus-5-5» раньше «opus-5».
ЦЕНЫ = (
    ("fable-5-1", 10.0, 50.0, 0.25), ("mythos", 10.0, 50.0, 1.0),
    ("fable", 10.0, 50.0, 1.0),
    ("opus-5-5", 4.0, 20.0, 0.20), ("opus-5", 5.0, 25.0, 0.50),
    ("opus-4-8", 5.0, 25.0, 0.50), ("opus-4-7", 5.0, 25.0, 0.50),
    ("opus-4-6", 5.0, 25.0, 0.50), ("opus-4-5", 5.0, 25.0, 0.50),
    ("opus-4", 15.0, 75.0, 1.50),
    ("sonnet-5", 2.0, 10.0, 0.20), ("sonnet", 3.0, 15.0, 0.30),
    ("haiku-4-5", 1.0, 5.0, 0.10), ("haiku", 0.8, 4.0, 0.08),
)
ЗАПИСЬ_5М, ЗАПИСЬ_1Ч = 1.25, 2.0


def цена(model: str) -> tuple[float, float, float] | None:
    """Цены модели или None, если модель не Claude (openclaude, локальные)."""
    m = (model or "").lower()
    for ключ, вход, выход, чтение in ЦЕНЫ:
        if ключ in m:
            return вход, выход, чтение
    return None


def доллары(model: str, inp: int, out: int, cr: int, cw5: int, cw1: int) -> float:
    ц = цена(model)
    if ц is None:
        return 0.0
    вход, выход, чтение = ц
    return (inp * вход + out * выход + cr * чтение
            + cw5 * вход * ЗАПИСЬ_5М + cw1 * вход * ЗАПИСЬ_1Ч) / 1e6


def _имя(path: str) -> str:
    return engines.slug_for(path)


def _файл(path: str, вид: str) -> Path:
    return КЭШ / f"{_имя(path)}.{вид}.json"


def _записать(p: Path, данные: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(данные, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def _прочитать(p: Path) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# --- папка ---------------------------------------------------------------

def обойти_папку(корень: str) -> dict:
    """
    Обойти папку проекта: вес, файлы, папки, типы, крупные и свежие файлы,
    агрегаты по каждой папке (вес, файлов, последняя правка внутри).

    Ссылки и точки соединения не проходим: они уводят за пределы проекта и
    дают циклы. Недоступное пропускаем молча — это не ошибка проекта.
    """
    начало = time.time()
    корень = str(Path(корень))
    всего_байт = файлов = папок = 0
    типы: dict[str, list[int]] = {}
    крупные: list[tuple[int, str]] = []
    свежие: list[tuple[float, str, int]] = []
    агрегаты: dict[str, list] = {}           # rel -> [байт, файлов, последняя правка]
    неполный = False
    стек = [""]
    порядок: list[str] = []
    while стек:
        rel = стек.pop()
        порядок.append(rel)
        абс = os.path.join(корень, rel) if rel else корень
        свои = [0, 0, 0.0]
        try:
            with os.scandir(абс) as it:
                for e in it:
                    if файлов + папок > ПРЕДЕЛ_ЗАПИСЕЙ or time.time() - начало > ПРЕДЕЛ_СЕКУНД:
                        неполный = True
                        break
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            папок += 1
                            стек.append(os.path.join(rel, e.name) if rel else e.name)
                            continue
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    размер, когда = st.st_size, st.st_mtime
                    файлов += 1
                    всего_байт += размер
                    свои[0] += размер
                    свои[1] += 1
                    свои[2] = max(свои[2], когда)
                    ext = os.path.splitext(e.name)[1].lower() or "(без)"
                    т = типы.setdefault(ext, [0, 0])
                    т[0] += 1
                    т[1] += размер
                    путь = os.path.join(rel, e.name) if rel else e.name
                    крупные.append((размер, путь))
                    свежие.append((когда, путь, размер))
                    if len(крупные) > 400:
                        крупные = sorted(крупные, reverse=True)[:50]
                    if len(свежие) > 400:
                        свежие = sorted(свежие, reverse=True)[:60]
        except OSError:
            pass
        if len(агрегаты) < ПРЕДЕЛ_ПАПОК:
            агрегаты[rel] = свои
        if неполный:
            break
    # Свести свои цифры папок к полным (со всем содержимым): от глубоких к
    # мелким, каждая отдаёт своё родителю.
    for rel in sorted(агрегаты, key=lambda r: -r.count(os.sep) if r else 1):
        if not rel:
            continue
        родитель = os.path.dirname(rel)
        if родитель in агрегаты:
            р, с = агрегаты[родитель], агрегаты[rel]
            р[0] += с[0]
            р[1] += с[1]
            р[2] = max(р[2], с[2])
    сейчас = time.time()
    свежие = sorted(свежие, reverse=True)[:60]
    return {
        "корень": корень, "снято": сейчас, "длилось": round(сейчас - начало, 2),
        "неполный": неполный, "байт": всего_байт, "файлов": файлов, "папок": папок,
        "типы": sorted(([k, v[0], v[1]] for k, v in типы.items()),
                       key=lambda x: -x[2])[:14],
        "крупные": [[p, s] for s, p in sorted(крупные, reverse=True)[:15]],
        "свежие": [[p, m, s] for m, p, s in свежие[:40]],
        "за_сутки": sum(1 for m, _, _ in свежие if сейчас - m < 86400),
        "последняя_правка": свежие[0][0] if свежие else None,
        "папки": агрегаты,
    }


# --- транскрипты ----------------------------------------------------------

def _пути(o: dict) -> list[tuple[str, str]]:
    """(вид, путь) из вызовов инструментов в строке транскрипта."""
    msg = o.get("message")
    if not isinstance(msg, dict):
        return []
    out = []
    for b in msg.get("content") or []:
        if not isinstance(b, dict) or b.get("type") != "tool_use":
            continue
        name = str(b.get("name") or "")
        вид = "w" if name in ПРАВКА else "r" if name in ЧТЕНИЕ else ""
        if not вид:
            continue
        args = b.get("input") or {}
        if not isinstance(args, dict):
            continue
        for key in ("file_path", "notebook_path", "path"):
            p = args.get(key)
            if isinstance(p, str) and p:
                out.append((вид, p))
                break
    return out


def _время(ts: Any) -> float:
    if not isinstance(ts, str):
        return 0.0
    try:
        from datetime import datetime
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _новое_состояние() -> dict:
    return {"файлы": {}, "минуты": {}, "модели": {}, "движки": {},
            "касания": {}, "инструменты": {}, "сессии": 0, "первое": None,
            "последнее": None}


def дочитать(состояние: dict, файл: Path, движок: str, корень: str) -> bool:
    """
    Дочитать один транскрипт с сохранённого смещения. Возвращает, было ли новое.

    Касания путей храним относительно корня проекта (в нижнем регистре, с
    обратной косой), чужие пути — как есть под префиксом «>».
    """
    ключ = str(файл)
    запись = состояние["файлы"].get(ключ)
    try:
        размер = файл.stat().st_size
    except OSError:
        return False
    if запись is None:
        запись = [0, ""]
        состояние["файлы"][ключ] = запись
        состояние["сессии"] += 1
    смещение, последний = запись
    if размер < смещение:            # файл усекли — начать сначала нельзя честно,
        запись[0] = размер           # поэтому просто продолжаем с конца
        return False
    if размер == смещение:
        return False
    with open(файл, "rb") as fh:
        fh.seek(смещение)
        data = fh.read(размер - смещение)
    cut = data.rfind(b"\n")
    if cut < 0:
        return False
    запись[0] = смещение + cut + 1
    корень_н = корень.lower().rstrip("\\/") + "\\"
    for i, line in enumerate(data[:cut].decode("utf-8", errors="replace").split("\n")):
        if i % 3000 == 2999:
            time.sleep(0.001)        # делиться процессором, а не жечь ядро
        if not line.strip():
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if not isinstance(o, dict):
            continue
        t = _время(o.get("timestamp"))
        for вид, p in _пути(o):
            п = p.replace("/", "\\").lower()
            rel = п[len(корень_н):] if п.startswith(корень_н) else ">" + п
            к = состояние["касания"].setdefault(rel, [0, 0, 0.0])
            к[0 if вид == "r" else 1] += 1
            к[2] = max(к[2], t)
        msg = o.get("message")
        if not isinstance(msg, dict):
            continue
        for b in msg.get("content") or []:
            if isinstance(b, dict) and b.get("type") == "tool_use":
                n = str(b.get("name") or "?")
                состояние["инструменты"][n] = состояние["инструменты"].get(n, 0) + 1
        u = msg.get("usage")
        mid = str(msg.get("id") or "")
        if not isinstance(u, dict) or (mid and mid == последний):
            continue
        последний = mid or последний
        inp = int(u.get("input_tokens") or 0)
        out = int(u.get("output_tokens") or 0)
        cr = int(u.get("cache_read_input_tokens") or 0)
        cw = int(u.get("cache_creation_input_tokens") or 0)
        if not (inp or out or cr or cw):
            continue
        model = str(msg.get("model") or "")
        # Запись кэша делится на вёдра по сроку: у часового цена вдвое выше.
        # Без разбивки считаем всё пятиминутным (так пишут старые версии).
        cc = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
        cw1 = int(cc.get("ephemeral_1h_input_tokens") or 0)
        cw5 = cw - cw1 if cw >= cw1 else int(cc.get("ephemeral_5m_input_tokens") or 0)
        # Центы, целым числом: суммы копятся годами, и плавающая точка в
        # сотнях тысяч сложений начала бы врать в последних знаках.
        центы = round(доллары(model, inp, out, cr, cw5, cw1) * 100)
        строка = (1, inp, out, cr, cw, центы)
        if t:
            м = str(int(t // 60))
            b = состояние["минуты"].setdefault(м, [0, 0, 0, 0, 0, 0])
            while len(b) < 6:
                b.append(0)
            for j, v in enumerate(строка):
                b[j] += v
            состояние["первое"] = t if not состояние["первое"] else min(состояние["первое"], t)
            состояние["последнее"] = max(состояние["последнее"] or 0, t)
        for свод, имя in ((состояние["модели"], model or "?"), (состояние["движки"], движок)):
            s = свод.setdefault(имя, [0, 0, 0, 0, 0, 0])
            while len(s) < 6:
                s.append(0)
            for j, v in enumerate(строка):
                s[j] += v
    запись[1] = последний
    return True


def транскрипты(корень: str) -> list[tuple[Path, str]]:
    """Все транскрипты проекта у всех движков, с субагентами."""
    out = []
    for имя in engines.ENGINES:
        каталог = engines.projects_dir(имя) / engines.slug_for(корень)
        if каталог.is_dir():
            out.extend((f, имя) for f in каталог.rglob("*.jsonl"))
    return out


# --- сводки для панели ----------------------------------------------------

def _сумма(ряды) -> list[int]:
    s = [0, 0, 0, 0, 0, 0]
    for b in ряды:
        for j in range(min(6, len(b))):
            s[j] += b[j]
    return s


def сводка_расхода(с: dict | None, сейчас: float | None = None) -> dict | None:
    """Малая сводка для ячейки на карте и шапки окна."""
    if not с:
        return None
    сейчас = сейчас or time.time()
    минуты = с.get("минуты") or {}
    def за(секунд):
        порог = (сейчас - секунд) // 60
        return _сумма(v for k, v in минуты.items() if int(k) >= порог)
    всего = _сумма(минуты.values())
    сутки, неделя, месяц = за(86400), за(7 * 86400), за(30 * 86400)
    часы = [0] * 24
    дни_недели = [0] * 7
    по_дням: dict[str, int] = {}
    for k, v in минуты.items():
        lt = time.localtime(int(k) * 60)
        вес = v[1] + v[2] + v[3] + v[4]
        часы[lt.tm_hour] += вес
        дни_недели[lt.tm_wday] += вес
        день = time.strftime("%Y-%m-%d", lt)
        по_дням[день] = по_дням.get(день, 0) + вес
    пиковый = max(по_дням.items(), key=lambda kv: kv[1]) if по_дням else None
    вход_всего = всего[1] + всего[3] + всего[4]
    return {
        "сообщений": всего[0], "вход": всего[1], "выход": всего[2],
        "кэш_чтение": всего[3], "кэш_запись": всего[4],
        "токенов": всего[1] + всего[2] + всего[3] + всего[4],
        "сутки": сутки[1] + сутки[2] + сутки[3] + сутки[4], "сутки_сообщений": сутки[0],
        "неделя": неделя[1] + неделя[2] + неделя[3] + неделя[4],
        "попадание_кэша": round(всего[3] / вход_всего * 100, 1) if вход_всего else None,
        "на_сообщение": round((всего[1] + всего[3] + всего[4]) / всего[0]) if всего[0] else None,
        # Сколько это стоило бы по ценам API (только модели Claude; openclaude
        # и локальные модели в сумму не входят — их цена не по этому прайсу).
        "доллары": round(всего[5] / 100, 2),
        "доллары_сутки": round(сутки[5] / 100, 2),
        "доллары_неделя": round(неделя[5] / 100, 2),
        "доллары_месяц": round(месяц[5] / 100, 2),
        "доллары_по_моделям": {k: round(v[5] / 100, 2) for k, v in (с.get("модели") or {}).items()
                               if len(v) > 5 and v[5]},
        "модели": {k: v for k, v in sorted((с.get("модели") or {}).items(),
                                          key=lambda kv: -(kv[1][1] + kv[1][2] + kv[1][3] + kv[1][4]))[:8]},
        "движки": с.get("движки") or {},
        "сессий": с.get("сессии") or 0,
        "первое": с.get("первое"), "последнее": с.get("последнее"),
        "часы": часы, "дни_недели": дни_недели,
        "пиковый_день": пиковый, "активных_дней": len(по_дням),
        "инструменты": dict(sorted((с.get("инструменты") or {}).items(),
                                   key=lambda kv: -kv[1])[:10]),
    }


def ряд(с: dict | None, шаг: str, от: float, до: float) -> list[list]:
    """Ряд активности [начало, сообщений, токенов, центов] с шагом minute/hour/day."""
    if not с:
        return []
    ширина = {"minute": 60, "hour": 3600, "day": 86400}.get(шаг, 86400)
    корзины: dict[int, list[int]] = {}
    for k, v in (с.get("минуты") or {}).items():
        t = int(k) * 60
        if t < от or t >= до:
            continue
        if шаг == "day":
            lt = time.localtime(t)
            начало = int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)))
        else:
            начало = t - t % ширина
        b = корзины.setdefault(начало, [0, 0, 0])
        b[0] += v[0]
        b[1] += v[1] + v[2] + v[3] + v[4]
        b[2] += v[5] if len(v) > 5 else 0
    return [[k, *v] for k, v in sorted(корзины.items())]


def сводка_папки(ф: dict | None, касания: dict | None, сейчас: float | None = None) -> dict | None:
    if not ф:
        return None
    сейчас = сейчас or time.time()
    касания = касания or {}
    тёплых = sum(1 for k, v in касания.items() if not k.startswith(">") and сейчас - v[2] < 7 * 86400)
    out = {k: ф.get(k) for k in ("байт", "файлов", "папок", "неполный", "снято",
                                "за_сутки", "последняя_правка", "типы", "крупные", "свежие")}
    out["тёплых_путей"] = тёплых
    out["касаний"] = sum(v[0] + v[1] for k, v in касания.items() if not k.startswith(">"))
    return out


def дерево(корень: str, rel: str, ф: dict | None, касания: dict | None) -> dict:
    """
    Дети одной папки для проводника: папки с весом, числом файлов, последней
    правкой и теплом (сколько раз модели читали/правили что-то внутри), и
    файлы с тем же. Список папки берётся с диска сейчас, агрегаты — из обхода.
    """
    корень_п = Path(корень).resolve()
    цель = (корень_п / rel).resolve() if rel else корень_п
    if корень_п != цель and корень_п not in цель.parents:
        raise ValueError("путь вне проекта")
    агрегаты = (ф or {}).get("папки") or {}
    касания = касания or {}
    # Тепло папки — сумма касаний всего, что внутри (по префиксу).
    def тепло(rel_путь: str, папка: bool) -> list:
        ключ = rel_путь.lower()
        if not папка:
            return касания.get(ключ, [0, 0, 0.0])
        r = w = 0
        last = 0.0
        префикс = ключ + "\\"
        for k, v in касания.items():
            if k.startswith(префикс):
                r += v[0]
                w += v[1]
                last = max(last, v[2])
        return [r, w, last]
    папки, файлы = [], []
    try:
        with os.scandir(цель) as it:
            for e in it:
                try:
                    if e.is_symlink():
                        continue
                    путь = os.path.join(rel, e.name) if rel else e.name
                    if e.is_dir(follow_symlinks=False):
                        а = агрегаты.get(путь)
                        папки.append({"имя": e.name, "путь": путь,
                                      "байт": а[0] if а else None, "файлов": а[1] if а else None,
                                      "правка": а[2] if а else None,
                                      "тепло": тепло(путь, True)})
                    else:
                        st = e.stat(follow_symlinks=False)
                        файлы.append({"имя": e.name, "путь": путь, "байт": st.st_size,
                                      "правка": st.st_mtime, "тепло": тепло(путь, False)})
                except OSError:
                    continue
    except OSError as exc:
        raise ValueError(f"папка не читается: {exc}") from exc
    папки.sort(key=lambda x: -((x["тепло"][0] + 3 * x["тепло"][1]) * 1e12 + (x["байт"] or 0)))
    файлы.sort(key=lambda x: -((x["тепло"][0] + 3 * x["тепло"][1]) * 1e12 + x["байт"]))
    return {"папка": rel, "папки": папки[:300], "файлы": файлы[:500],
            "ещё": max(0, len(папки) - 300) + max(0, len(файлы) - 500)}


def горячие(касания: dict | None, сколько: int = 15) -> list:
    """Самые посещаемые пути проекта (правка весит втрое больше чтения)."""
    строки = [[k, v[0], v[1], v[2]] for k, v in (касания or {}).items() if not k.startswith(">")]
    строки.sort(key=lambda x: -(x[1] + 3 * x[2]))
    return строки[:сколько]


# --- чтение кэша панелью ---------------------------------------------------

class Кэш:
    """Панель читает готовое. Файл перечитывается, только если он изменился."""

    def __init__(self) -> None:
        self._память: dict[str, tuple[float, Any]] = {}

    def _взять(self, p: Path) -> Any:
        try:
            m = p.stat().st_mtime
        except OSError:
            return None
        был = self._память.get(str(p))
        if был and был[0] == m:
            return был[1]
        данные = _прочитать(p)
        self._память[str(p)] = (m, данные)
        return данные

    def папка(self, path: str) -> dict | None:
        return self._взять(_файл(path, "fs"))

    def расход(self, path: str) -> dict | None:
        return self._взять(_файл(path, "act"))

    def для_карты(self, path: str) -> dict:
        """Две малые сводки для ячеек на карте. Только из памяти/кэша."""
        ф, р = self.папка(path), self.расход(path)
        с = сводка_расхода(р)
        return {
            "facts": ({k: ф.get(k) for k in ("байт", "файлов", "папок", "неполный",
                                              "за_сутки", "последняя_правка")}
                      | {"тёплых_путей": sum(1 for k, v in ((р or {}).get("касания") or {}).items()
                                              if not k.startswith(">") and time.time() - v[2] < 7 * 86400)})
                     if ф else None,
            "spend": ({k: с[k] for k in ("токенов", "сутки", "неделя", "сообщений",
                                          "попадание_кэша", "доллары", "доллары_сутки",
                                          "доллары_неделя", "сессий")} if с else None),
        }


# --- обходчик --------------------------------------------------------------

def _жив(pid: int) -> bool:
    try:
        import psutil
        return psutil.pid_exists(pid)
    except ImportError:
        return True


def круг(проекты: list[str], родитель: int | None = None) -> None:
    """Один круг по проектам: дочитать транскрипты, обновить устаревшие обходы."""
    for корень in проекты:
        if родитель and not _жив(родитель):
            sys.exit(0)
        # Расход — всегда (дочитывание дешёвое, когда нового нет).
        фа = _файл(корень, "act")
        с = _прочитать(фа) or _новое_состояние()
        было = False
        for f, движок in транскрипты(корень):
            было = дочитать(с, f, движок, корень) or было
        if было or not фа.exists():
            _записать(фа, с)
        # Папка — раз в ПАПКА_КАЖДЫЕ.
        фф = _файл(корень, "fs")
        старый = _прочитать(фф)
        if not старый or time.time() - (старый.get("снято") or 0) > ПАПКА_КАЖДЫЕ:
            if Path(корень).is_dir():
                _записать(фф, обойти_папку(корень))
        time.sleep(0.2)


def рабочий(родитель: int, список: Path) -> None:
    """
    Жить, пока жив родитель: читать список проектов (его пишет панель) и
    обходить их по кругу. Порядок — как в списке: панель ставит первыми
    работающие, чтобы их цифры были свежее.
    """
    while _жив(родитель):
        проекты = _прочитать(список) or []
        начало = time.time()
        try:
            круг([p for p in проекты if isinstance(p, str)], родитель)
        except SystemExit:
            raise
        except Exception as exc:              # круг не должен ронять обходчик
            print(f"круг сорвался: {type(exc).__name__}: {exc}", flush=True)
        # Круг по делу — не чаще раза в минуту.
        time.sleep(max(5.0, 60.0 - (time.time() - начало)))


if __name__ == "__main__":
    if "--worker" in sys.argv:
        i = sys.argv.index("--parent")
        рабочий(int(sys.argv[i + 1]), КЭШ / "проекты.json")
