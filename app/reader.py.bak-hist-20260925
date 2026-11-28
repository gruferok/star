"""
Чтение содержимого офиса по требованию.

Хранилище знаний и архив сессий показываются оглавлением, а содержимое
достаётся только когда его открыли. Это тот же принцип, вокруг которого
собран весь проект: читать стоит дорого, поэтому читаем то, что смотрят,
и ровно тогда, когда смотрят.

Транскрипт читается с хвоста: файл живой сессии растёт неограниченно, а
интересен всегда конец.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import engines
from discovery import OFFICE_DIR, slug_for

MAX_DOC = 200_000        # символов документа — дальше панель всё равно не читают
TAIL_BYTES = 700_000     # сколько хвоста транскрипта разбирать
MAX_TEXT = 4_000         # символов на одну реплику

SID_RE = re.compile(r"[0-9a-fA-F-]{6,64}")

# Ключи, по которым видно, к чему был вызван инструмент. Порядок важен:
# берём первый подходящий, чтобы строка читалась как действие, а не как JSON.
TOOL_HINT = ("file_path", "command", "pattern", "path", "url", "query",
             "prompt", "description", "notebook_path")


def read_knowledge(project: str, name: str) -> dict:
    """
    Отдать один раздел хранилища.

    Имя приходит от клиента, поэтому путь собирается и проверяется, а не
    подставляется: без сверки каталога «../» выпускает чтение за пределы
    хранилища на любой файл, доступный процессу.
    """
    base = (Path(project) / OFFICE_DIR / "knowledge").resolve()
    target = (base / name).resolve()
    if target.parent != base or not target.is_file():
        raise ValueError("нет такого раздела")
    text = target.read_text(encoding="utf-8", errors="replace")
    st = target.stat()
    return {
        "file": name,
        "size": st.st_size,
        "at": st.st_mtime,
        "text": text[:MAX_DOC],
        "truncated": len(text) > MAX_DOC,
    }


def _memory_dir(project: str, engine: str) -> Path:
    return (engines.projects_dir(engine) / slug_for(project) / "memory").resolve()


def read_memory_file(project: str, name: str, engine: str = engines.DEFAULT) -> dict:
    """
    Одна запись постоянной памяти проекта.

    Та же сверка каталога, что и у хранилища: имя приходит от клиента, и
    «../» без проверки выпускает чтение куда угодно. Движок тоже приходит от
    клиента, поэтому сводится к известному имени в engines.get, а не
    подставляется в путь как есть.
    """
    base = _memory_dir(project, engine)
    target = (base / name).resolve()
    if target.parent != base or not target.is_file():
        raise ValueError("нет такой записи памяти")
    st = target.stat()
    text = target.read_text(encoding="utf-8", errors="replace")
    return {"file": name, "engine": engines.resolve(engine),
            "size": st.st_size, "at": st.st_mtime,
            "text": text[:MAX_DOC], "truncated": len(text) > MAX_DOC}


def drop_memory_file(project: str, name: str, engine: str = engines.DEFAULT) -> dict:
    """Удалить запись памяти. Оглавление правит модель, мы его не трогаем."""
    info = read_memory_file(project, name, engine)
    (_memory_dir(project, engine) / name).unlink()
    return {"removed": name, "engine": info["engine"], "bytes": info["size"]}


def _tool_line(block: dict) -> str:
    name = str(block.get("name", "?"))
    args = block.get("input")
    if not isinstance(args, dict):
        return name
    for key in TOOL_HINT:
        if key in args:
            return f"{name}: {str(args[key])[:160]}"
    return name


def _result_text(block: dict) -> str:
    content = block.get("content")
    if isinstance(content, list):
        content = "".join(b.get("text", "") for b in content if isinstance(b, dict))
    text = str(content or "").strip()
    if not text:
        return "пусто"
    head = text.splitlines()[0][:160]
    return head + (f"  … всего {len(text)} симв." if len(text) > len(head) else "")


def _blocks(obj: dict) -> list[dict[str, Any]]:
    """Одна строка транскрипта — ноль или несколько строк для чтения."""
    kind = obj.get("type")
    at = obj.get("timestamp")
    msg = obj.get("message")

    if kind == "summary":
        return [{"role": "system", "kind": "note",
                 "text": str(obj.get("summary", ""))[:MAX_TEXT], "at": at}]
    if not isinstance(msg, dict):
        return []

    role = str(msg.get("role") or kind or "?")
    content = msg.get("content")
    if isinstance(content, str):
        return ([{"role": role, "kind": "text", "text": content[:MAX_TEXT], "at": at}]
                if content.strip() else [])

    out: list[dict[str, Any]] = []
    for b in content if isinstance(content, list) else []:
        if not isinstance(b, dict):
            continue
        bt = b.get("type")
        if bt == "text" and str(b.get("text", "")).strip():
            out.append({"role": role, "kind": "text",
                        "text": str(b["text"])[:MAX_TEXT], "at": at})
        elif bt == "thinking" and str(b.get("thinking", "")).strip():
            out.append({"role": role, "kind": "thinking",
                        "text": str(b["thinking"])[:MAX_TEXT], "at": at})
        elif bt == "tool_use":
            out.append({"role": role, "kind": "tool", "text": _tool_line(b), "at": at})
        elif bt == "tool_result":
            out.append({"role": "tool", "kind": "result",
                        "text": _result_text(b), "at": at})
    return out


AGENT_RE = re.compile(r"agent-[0-9a-fA-F]{6,40}\.jsonl")


def read_transcript(project: str, sid: str, limit: int = 80,
                    agent: str = "", engine: str = engines.DEFAULT) -> dict:
    """
    Хвост переписки сессии — включая закрытые, до compact и clear.

    Это и есть чтение чужой сессии: подключиться к процессу, запущенному мимо
    супервизора, нельзя, а его транскрипт лежит на диске и пишется вживую.

    Субагент лежит в подкаталоге своей сессии; имя файла приходит от клиента,
    поэтому сверяется с образцом, а не подставляется как есть.

    Движок обязателен для верного корня: у openclaude свой каталог проектов,
    и без него открытие записи из архива возвращало «нет такой сессии».
    """
    if not SID_RE.fullmatch(sid):
        raise ValueError("неверный идентификатор сессии")
    root = engines.projects_dir(engine) / slug_for(project)
    if agent:
        if not AGENT_RE.fullmatch(agent):
            raise ValueError("неверное имя субагента")
        matches = list((root / sid).rglob(agent))
        if not matches:
            raise ValueError("нет такого субагента")
        f = matches[0]
    else:
        f = root / f"{sid}.jsonl"
    if not f.is_file():
        raise ValueError("нет такой сессии")

    st = f.stat()
    with f.open("rb") as fh:
        if st.st_size > TAIL_BYTES:
            fh.seek(st.st_size - TAIL_BYTES)
            fh.readline()      # первая строка обрезана посередине — выбрасываем
        raw = fh.read().decode("utf-8", errors="replace")

    rows: list[dict[str, Any]] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            rows.extend(_blocks(obj))

    limit = max(1, min(400, limit))
    return {
        "id": sid,
        "engine": engines.resolve(engine),
        "size": st.st_size,
        "at": st.st_mtime,
        "shown": min(limit, len(rows)),
        "total": len(rows),
        "partial": st.st_size > TAIL_BYTES,
        "rows": rows[-limit:],
    }
