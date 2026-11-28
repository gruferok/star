"""
Удаление ячеек в двух режимах.

Убрать с карты — решение о показе: файлы остаются на месте, ячейку можно
вернуть. Стереть вместе с данными — необратимо, поэтому здесь есть только
одна операция, и она обязана сначала показать, что именно исчезнет.

Границы жёсткие: удаляется то, что породил Claude Code и это приложение —
транскрипты, офис, архив. Исходники проекта не трогаются никогда, даже если
об этом попросить: приложение управляет сессиями, а не содержимым работы.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import engines
from discovery import OFFICE_DIR, slug_for


def _size(p: Path) -> int:
    if p.is_file():
        try:
            return p.stat().st_size
        except OSError:
            return 0
    total = 0
    for f in p.rglob("*"):
        try:
            if f.is_file():
                total += f.stat().st_size
        except OSError:
            continue
    return total


def targets(project: str) -> list[dict]:
    """
    Что именно будет удалено. Считается до удаления и показывается человеку.

    Каталог исходников проекта в список не попадает и попасть не может.

    Транскрипты перечисляются по каждому движку отдельно: у каждого свой
    корень, и человек должен видеть, что исчезнет и там, и там.
    """
    out = []
    for eng, _root in engines.roots():
        tr = engines.projects_dir(eng) / slug_for(project)
        if not tr.is_dir():
            continue
        n = len(list(tr.glob("*.jsonl")))
        subs = len(list(tr.rglob("agent-*.jsonl")))
        out.append({"kind": "transcripts", "engine": eng, "path": str(tr),
                    "bytes": _size(tr),
                    "what": f"{eng}: транскрипты сессий {n}, субагентов {subs}"})
    office = Path(project) / OFFICE_DIR
    if office.is_dir():
        out.append({"kind": "office", "path": str(office), "bytes": _size(office),
                    "what": "офис: задачи, штат, хранилище знаний, архив"})
    return out


def purge(project: str, store=None) -> dict:
    """Удалить данные ячейки. Вызывать только после явного подтверждения."""
    plan = targets(project)
    removed, failed = [], []
    for t in plan:
        p = Path(t["path"])
        try:
            shutil.rmtree(p)
            removed.append(t)
        except OSError as exc:
            failed.append({**t, "error": str(exc)})

    if store is not None:
        with store._conn() as c:
            c.execute("DELETE FROM project_prefs WHERE path=?", (project,))
            c.execute("DELETE FROM sessions WHERE cwd=? COLLATE NOCASE", (project,))
    return {"removed": removed, "failed": failed,
            "bytes": sum(t["bytes"] for t in removed)}


def drop_session(project: str, sid: str, engine: str = engines.DEFAULT) -> dict:
    """
    Стереть одну сессию: её транскрипт и транскрипты её субагентов.

    Нужно для разовых сессий, которые незачем держать в архиве, — при этом
    остальная история проекта остаётся нетронутой. Движок берётся из строки
    архива: одинаковых идентификаторов у движков не бывает, но и искать
    вслепую в чужом корне незачем.
    """
    import re
    if not re.fullmatch(r"[0-9a-fA-F-]{6,64}", sid):
        raise ValueError("неверный идентификатор сессии")
    root = engines.projects_dir(engine) / slug_for(project)
    f = root / f"{sid}.jsonl"
    subs = root / sid
    freed = 0
    gone = []
    if f.is_file():
        freed += _size(f)
        f.unlink()
        gone.append(str(f))
    if subs.is_dir():
        freed += _size(subs)
        shutil.rmtree(subs, ignore_errors=True)
        gone.append(str(subs))
    if not gone:
        raise ValueError("нет такой сессии")
    return {"removed": gone, "bytes": freed}
