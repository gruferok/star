"""
Упаковщик: переносной набор Python под цель узла из встраиваемого
интерпретатора python.org и колёс с PyPI. Хэш набора — от цели, версии
интерпретатора и точных имён колёс после разрешения: одинаковое объявление
даёт тот же набор, обновление колеса на PyPI — новый, старый живёт дальше.

Сеть нужна один раз на версию: интерпретатор и колёса кэшируются в
nodes/downloads/, сборка сначала пробует их без сети.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

import jobspec

TAGS = {"win-amd64": ["win_amd64"],
        "linux-amd64": ["manylinux_2_17_x86_64", "manylinux2014_x86_64", "manylinux_2_28_x86_64"],
        "linux-arm64": ["manylinux_2_17_aarch64", "manylinux2014_aarch64", "manylinux_2_28_aarch64"]}
FILES_DIR = Path(__file__).resolve().parent / "bundle_files"
PIP_TIMEOUT = 1800
# Ошибка сборки не бракует пресет навсегда: сеть моргнула один раз — через
# столько секунд `status()` снова предложит планировщику попробовать. Без
# срока разовый сбой PyPI/python.org на старте панели держал бы пресет
# «разбитым» до перезапуска — а планировщик валит НОВЫЕ задачи немедленно,
# пока status() говорит error (см. Scheduler.place).
ERROR_COOLDOWN = 600.0


def embed_url(version: str) -> str:
    return f"https://www.python.org/ftp/python/{version}/python-{version}-embed-amd64.zip"


class Packer:
    def __init__(self, root: Path, store, cfg_get, log=print, python_exe: str = sys.executable):
        self.root = Path(root)
        self.store = store
        self.cfg_get = cfg_get
        self.log = log
        self.python_exe = python_exe
        self.downloads = self.root / "downloads"
        self.wheels = self.downloads / "wheels"
        self.bundles = self.root / "bundles"
        for d in (self.wheels, self.bundles):
            d.mkdir(parents=True, exist_ok=True)
        self._locks: dict[str, threading.Lock] = {}
        self._state: dict[str, dict] = {}
        self._guard = threading.Lock()

    # --- что есть --------------------------------------------------------

    def supports(self, target: str) -> bool:
        return target == "win-amd64"

    def find(self, decl: dict, target: str) -> dict | None:
        key = jobspec.decl_key(decl, target)
        b = self.store.bundle_find(key)
        if b and Path(b["path"]).exists():
            return b
        return None

    def status(self, decl: dict, target: str) -> dict:
        key = jobspec.decl_key(decl, target)
        with self._guard:
            st = dict(self._state.get(key) or {})
        if st.get("state") == "building":
            return st
        if st.get("state") == "error":
            if time.time() - float(st.get("at") or 0) < ERROR_COOLDOWN:
                return st
            # Протухла: планировщик снова видит "none" и сам попросит сборку —
            # запись в self._state не трогаем, ensure_async её перезапишет.
        b = self.find(decl, target)
        return {"state": "ready", "hash": b["hash"]} if b else {"state": "none"}

    def _lock(self, key: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    def ensure(self, decl: dict, target: str) -> dict:
        key = jobspec.decl_key(decl, target)
        with self._lock(key):
            b = self.find(decl, target)
            if b:
                return b
            with self._guard:
                self._state[key] = {"state": "building"}
            try:
                m = self.build(decl, target)
            except Exception as exc:
                with self._guard:
                    self._state[key] = {"state": "error", "error": str(exc)[:300], "at": time.time()}
                raise
            with self._guard:
                self._state[key] = {"state": "ready", "hash": m["hash"]}
            return self.store.bundle(m["hash"])

    def ensure_async(self, decl: dict, target: str) -> None:
        key = jobspec.decl_key(decl, target)
        with self._guard:
            if (self._state.get(key) or {}).get("state") == "building":
                return
            self._state[key] = {"state": "building"}

        def run():
            try:
                self.ensure(decl, target)
            except Exception as exc:  # состояние уже записано в ensure
                self.log(f"набор {target} не собрался: {exc}")
        threading.Thread(target=run, name=f"packer-{key[:8]}", daemon=True).start()

    # --- сборка ------------------------------------------------------------

    def _download(self, url: str, dest: Path) -> Path:
        if dest.exists():
            return dest
        tmp = dest.with_suffix(dest.suffix + ".part")
        self.log(f"качаю {url}")
        with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        tmp.replace(dest)
        return dest

    def _embed_zip(self, version: str) -> Path:
        return self._download(embed_url(version), self.downloads / f"python-{version}-embed-amd64.zip")

    def _pip_download(self, packages: list[str], target: str, python: str, dest: Path,
                      find_links: Path | None, offline: bool) -> None:
        cmd = [self.python_exe, "-m", "pip", "download", "--only-binary=:all:", "--python-version", python,
               "--implementation", "cp", "--abi", "cp" + python.replace(".", ""), "--dest", str(dest),
               "--disable-pip-version-check", "--no-input"]
        for tag in TAGS[target]:
            cmd += ["--platform", tag]
        if find_links:
            cmd += ["--find-links", str(find_links)]
        if offline:
            cmd += ["--no-index"]
        cmd += packages
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=PIP_TIMEOUT)
        if r.returncode:
            raise RuntimeError("pip download: " + (r.stderr or r.stdout).strip()[-800:])

    def _resolve_wheels(self, packages: list[str], target: str, python: str, find_links: Path | None) -> list[Path]:
        """Колёса ровно этого разрешения — в свежий каталог; кэш — для повторов без сети."""
        dest = Path(tempfile.mkdtemp(prefix="wheels-", dir=self.downloads))
        try:
            try:
                self._pip_download(packages, target, python, dest, find_links or self.wheels, offline=True)
            except RuntimeError as exc:
                if find_links:
                    raise
                self.log(f"без сети не разрешилось ({str(exc)[:80]}…), иду в PyPI")
                self._pip_download(packages, target, python, dest, self.wheels, offline=False)
            wheels = sorted(dest.glob("*.whl"))
            if not wheels:
                raise RuntimeError("pip download не оставил колёс")
        except Exception:
            # Любой срыв здесь — и dest, до этой строки нигде не помеченный
            # для чужой уборки, останется в downloads/ навсегда: build() чистит
            # его сам только когда _resolve_wheels вернулась успешно.
            shutil.rmtree(dest, ignore_errors=True)
            raise
        for w in wheels:  # в общий кэш — следующая сборка обойдётся без сети
            if not (self.wheels / w.name).exists():
                shutil.copy(w, self.wheels / w.name)
        return wheels

    @staticmethod
    def bundle_hash(target: str, python: str, wheel_names: list[str]) -> str:
        canon = json.dumps({"target": target, "python": python, "wheels": sorted(wheel_names)}, sort_keys=True)
        return hashlib.sha256(canon.encode("utf-8")).hexdigest()

    @staticmethod
    def _install_wheel(wheel: Path, site: Path, root: Path) -> None:
        # Колесо — zip с site-packages внутри; *.data/purelib|platlib — тоже
        # site-packages, scripts не создаются (задачи зовут python -m), data — в корень.
        with zipfile.ZipFile(wheel) as z:
            z.extractall(site)
        for data in site.glob("*.data"):
            for sub in data.iterdir():
                if sub.name in ("purelib", "platlib"):
                    shutil.copytree(sub, site, dirs_exist_ok=True)
                elif sub.name == "data":
                    shutil.copytree(sub, root, dirs_exist_ok=True)
            shutil.rmtree(data, ignore_errors=True)

    def _assemble_win(self, build: Path, embed: Path, wheels: list[Path], python: str) -> None:
        with zipfile.ZipFile(embed) as z:
            z.extractall(build)
        pth = next(build.glob("python*._pth"))
        text = pth.read_text(encoding="utf-8")
        # site-packages подключается строкой в ._pth: import site у встраиваемого
        # Python выключен нарочно, и без строки пакеты невидимы.
        if "Lib\\site-packages" not in text:
            text = text.rstrip("\n") + "\nLib\\site-packages\n"
        pth.write_text(text, encoding="utf-8")
        site = build / "Lib" / "site-packages"
        site.mkdir(parents=True, exist_ok=True)
        for w in wheels:
            self._install_wheel(w, site, build)
        for name in ("uzel_fs.py", "workload.py"):
            shutil.copy(FILES_DIR / name, build / name)

    @staticmethod
    def _zip_dir(src: Path, dst: Path) -> None:
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for p in sorted(src.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(src).as_posix())

    @staticmethod
    def _sha256(p: Path) -> str:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    def build(self, decl: dict, target: str, find_links: Path | None = None, embed_zip: Path | None = None) -> dict:
        if not self.supports(target):
            raise ValueError(f"цель {target}: упаковщик фазы 2 собирает только win-amd64")
        if decl.get("kind") != "python":
            raise ValueError("build: объявление среды kind=python")
        python = decl.get("python") or jobspec.PYTHON
        version = (self.cfg_get() or {}).get("python_embed") or "3.13.15"
        if not version.startswith(python):
            raise ValueError(f"nodes.python_embed={version} не подходит под python {python}")
        wheels = self._resolve_wheels(list(decl["packages"]), target, python, find_links)
        names = [w.name for w in wheels]
        h = self.bundle_hash(target, version, names)
        out = self.bundles / h
        if (out / "manifest.json").exists() and self.store.bundle(h):
            shutil.rmtree(wheels[0].parent, ignore_errors=True)
            return json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        embed = embed_zip or self._embed_zip(version)
        build = Path(tempfile.mkdtemp(prefix="bundle-", dir=self.root))
        try:
            self._assemble_win(build, embed, wheels, python)
            manifest = {"hash": h, "target": target, "kind": "python", "python": version,
                        "packages": list(decl["packages"]), "wheels": names,
                        "decl_key": jobspec.decl_key(decl, target), "archive": "bundle.zip",
                        "entry": "python.exe", "created_at": time.time()}
            (build / "bundle.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
            out.mkdir(parents=True, exist_ok=True)
            arc = out / "bundle.zip"
            self._zip_dir(build, arc)
            manifest["size"] = arc.stat().st_size
            manifest["sha256"] = self._sha256(arc)
            (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
            self.store.bundle_add(h, manifest, str(arc), manifest["size"])
            self.log(f"набор {target} {h[:12]}: {len(names)} колёс, {manifest['size'] >> 20} МБ")
            return manifest
        finally:
            shutil.rmtree(build, ignore_errors=True)
            shutil.rmtree(wheels[0].parent, ignore_errors=True)

    def add_native(self, path: Path, target: str) -> dict:
        """Готовый бинарник: хэшируется и кладётся как набор с одним файлом."""
        path = Path(path)
        h = self._sha256(path)
        out = self.bundles / h
        out.mkdir(parents=True, exist_ok=True)
        arc = out / "bundle.zip"
        with zipfile.ZipFile(arc, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(path, path.name)
            z.writestr("bundle.json", json.dumps({"kind": "native", "entry": path.name, "hash": h}))
        manifest = {"hash": h, "target": target, "kind": "native", "entry": path.name, "archive": "bundle.zip",
                    "size": arc.stat().st_size, "sha256": self._sha256(arc), "created_at": time.time(),
                    "decl_key": "native:" + h}
        (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        self.store.bundle_add(h, manifest, str(arc), manifest["size"])
        return manifest
