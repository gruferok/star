"""
Файлы ПК по ходу работы (привязанный режим узла).

Задача получает адрес прокси в UZEL_FS и пропуск в UZEL_FS_TOKEN; прокси
переводит запросы в файловый API панели, панель отвечает только внутри
разрешённых корней. Данные больше десятков мегабайт — снимком
(workspace.mode=snapshot), не отсюда: по Wi-Fi это ~4 МБ/с.

    import uzel_fs
    df = pandas.read_parquet(uzel_fs.open("C:/WORKS/fast/data/x.parquet"))
    uzel_fs.download("C:/WORKS/fast/config.json", "config.json")
    for e in uzel_fs.listdir("C:/WORKS/fast"): print(e["name"], e["dir"], e["size"])

Файл скачивается один раз в UZEL_FS_CACHE и дальше открывается с диска.
Панель недоступна дольше минуты — RuntimeError("UZEL_FS unavailable").
"""
from __future__ import annotations
import builtins, hashlib, os, json, pathlib, urllib.error, urllib.parse, urllib.request

BASE = os.environ.get("UZEL_FS", "")
TOKEN = os.environ.get("UZEL_FS_TOKEN", "")
CACHE = pathlib.Path(os.environ.get("UZEL_FS_CACHE") or ".uzel_fs")


class Unavailable(RuntimeError):
    pass


def _get(route: str, **params) -> bytes:
    if not BASE:
        raise Unavailable("UZEL_FS unavailable: задача запущена не в привязанном режиме")
    url = f"{BASE}/{route}?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace").strip()
        if exc.code == 503:
            raise Unavailable(body or "UZEL_FS unavailable") from None
        raise FileNotFoundError(body or f"HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        raise Unavailable(f"UZEL_FS unavailable: {exc.reason}") from None


def listdir(path: str) -> list[dict]:
    return json.loads(_get("ls", path=path))


def read_bytes(path: str, offset: int = 0, length: int | None = None) -> bytes:
    return _get("fs", path=path, offset=offset, len=length)


def download(path: str, local: str | os.PathLike) -> str:
    local = pathlib.Path(local)
    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_bytes(read_bytes(path))
    return str(local)


def open(path: str, mode: str = "rb", **kw):
    """Скачать раз в кэш и открыть как обычный файл (pandas, polars, csv — без раздумий)."""
    if any(c in mode for c in "wa+"):
        raise ValueError("uzel_fs.open — только чтение: файлы ПК задача не правит")
    key = hashlib.sha1(path.encode("utf-8")).hexdigest()[:16] + "-" + pathlib.PurePath(path).name
    local = CACHE / key
    if not local.exists():
        download(path, local)
    return builtins.open(local, mode, **kw)
