"""
Архив знаний проекта.

Модель сама решает, что убрать в архив, а что держать под рукой: кладёт файл
через тул и достаёт обратно по имени. Смысл в том, чтобы материалы
экспериментов не висели в рабочем каталоге и не попадались при обходе, но и
не терялись.

Сжатие — LZMA с максимальным уровнем: архив пишется редко, читается ещё реже,
а место экономит заметно на текстовых логах и выгрузках, которых у
экспериментов обычно больше всего.
"""
from __future__ import annotations

import json
import lzma
import shutil
import time
from dataclasses import asdict, dataclass
from pathlib import Path

ARCHIVE_DIR = ".claude/office/archive"
INDEX = "index.json"
PRESET = lzma.PRESET_EXTREME | 9


@dataclass
class Entry:
    name: str
    original: str
    size: int
    packed: int
    tags: list[str]
    note: str
    at: float

    @property
    def ratio(self) -> float:
        return (1 - self.packed / self.size) if self.size else 0.0


def _root(project: str) -> Path:
    return Path(project) / ARCHIVE_DIR


def _index_path(project: str) -> Path:
    return _root(project) / INDEX


def load_index(project: str) -> list[Entry]:
    p = _index_path(project)
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    out = []
    for d in raw:
        try:
            out.append(Entry(**d))
        except TypeError:
            continue
    return out


def _save_index(project: str, entries: list[Entry]) -> None:
    p = _index_path(project)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps([asdict(e) for e in entries], ensure_ascii=False, indent=2),
                   encoding="utf-8")
    tmp.replace(p)  # атомарно: индекс не должен пережить частичную запись


def store(project: str, source: str, tags: list[str] | None = None,
          note: str = "", drop_original: bool = True) -> Entry:
    src = Path(source)
    if not src.is_file():
        raise ValueError(f"нет такого файла: {source}")

    root = _root(project)
    root.mkdir(parents=True, exist_ok=True)
    name = src.name
    dest = root / (name + ".xz")
    n = 1
    while dest.exists():
        dest = root / f"{src.stem}.{n}{src.suffix}.xz"
        n += 1

    data = src.read_bytes()
    packed = lzma.compress(data, preset=PRESET)
    dest.write_bytes(packed)

    entry = Entry(
        name=dest.name, original=str(src.resolve()), size=len(data),
        packed=len(packed), tags=tags or [], note=note, at=time.time(),
    )
    entries = load_index(project)
    entries.append(entry)
    _save_index(project, entries)

    if drop_original:
        src.unlink()
    return entry


def restore(project: str, name: str, dest_dir: str | None = None) -> Path:
    entries = load_index(project)
    entry = next((e for e in entries if e.name == name), None)
    if entry is None:
        raise ValueError(f"нет в архиве: {name}")

    blob = (_root(project) / entry.name).read_bytes()
    data = lzma.decompress(blob)
    target = Path(dest_dir) if dest_dir else Path(entry.original).parent
    target.mkdir(parents=True, exist_ok=True)
    out = target / Path(entry.original).name
    out.write_bytes(data)
    return out


def summary(project: str) -> dict:
    """Компактная сводка для ячейки проекта на карте."""
    entries = load_index(project)
    size = sum(e.size for e in entries)
    packed = sum(e.packed for e in entries)
    return {
        "count": len(entries),
        "size": size,
        "packed": packed,
        "saved": size - packed,
        "ratio": (1 - packed / size) if size else 0.0,
        "tags": sorted({t for e in entries for t in e.tags}),
    }
