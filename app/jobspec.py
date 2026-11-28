"""
Спецификация задачи: как её пишет агент → как хранит панель → как её читает
узел. Три формы нарочно разные: агент пишет коротко («pack: data»), панель
хранит полную с умолчаниями и корнями снимка, узел получает только то, что
исполняет (без корней, секретов и размещения). Эталон проводной формы —
tools/fixtures/nodes/job_submit.json, его же читает Go-тест uzel.
"""
from __future__ import annotations

import hashlib
import json
import re

PYTHON = "3.13"
DEFAULT_EXCLUDE = [".git/**", "node_modules/**", "**/__pycache__/**", "data/**", ".venv/**", "venv/**"]
WORKSPACE_MODES = ("none", "snapshot", "attached")
NETWORK_MODES = ("none", "allow", "full")
STORAGE = ("disk", "ram")

MCP_DEFAULTS = ("снимок каталога проекта сессии (без .git, node_modules, data), диск, сеть none, "
                "preemptible, CPU 50 %, память 4096 МБ, час, артефакты out/** до 512 МБ")


def target_for(platform: str, arch: str) -> str | None:
    """Цель набора по инвентарю узла: linux и android делят один набор."""
    arch = {"amd64": "amd64", "x86_64": "amd64", "arm64": "arm64", "aarch64": "arm64"}.get(arch or "")
    if not arch:
        return None
    if platform == "windows":
        return f"win-{arch}"
    if platform == "darwin":
        return f"mac-{arch}"
    if platform in ("linux", "android"):
        return f"linux-{arch}"
    return None


def decl_key(decl: dict, target: str) -> str:
    """Ключ объявления среды: одинаковое объявление под одну цель → один ключ."""
    canon = {"kind": decl.get("kind"), "python": decl.get("python"), "target": target,
             "packages": sorted(decl.get("packages") or []),
             "extra_platform_tags": sorted(decl.get("extra_platform_tags") or [])}
    return hashlib.sha256(json.dumps(canon, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _glob_re(pattern: str) -> re.Pattern:
    # Та же грамматика, что у jobs.Glob на узле: ** — любые каталоги, * — внутри имени.
    p = pattern.replace("\\", "/")
    if p.startswith("./"):
        p = p[2:]
    out, i = "^", 0
    while i < len(p):
        if p.startswith("**/", i):
            out += "(?:.*/)?"; i += 3
        elif p.startswith("**", i):
            out += ".*"; i += 2
        elif p[i] == "*":
            out += "[^/]*"; i += 1
        elif p[i] == "?":
            out += "[^/]"; i += 1
        else:
            out += re.escape(p[i]); i += 1
    return re.compile(out + "$")


def glob_match(rel: str, pattern: str) -> bool:
    return bool(_glob_re(pattern).match(rel.replace("\\", "/")))


def _str(v, what: str, default: str = "") -> str:
    if v is None:
        return default
    if not isinstance(v, str):
        raise ValueError(f"{what}: нужна строка")
    return v


def _int(v, what: str, default: int, lo: int = 0, hi: int | None = None) -> int:
    if v is None:
        return default
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise ValueError(f"{what}: нужно число") from None
    if n < lo or (hi is not None and n > hi):
        raise ValueError(f"{what}: {n} вне {lo}..{hi if hi is not None else '∞'}")
    return n


def _strs(v, what: str) -> list[str]:
    if v is None:
        return []
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise ValueError(f"{what}: нужен список строк")
    return list(v)


def _pack(raw, presets: dict) -> dict:
    if raw is None:
        raise ValueError("pack: не указан (имя пресета, объявление среды, {hash} или shell)")
    if isinstance(raw, str):
        if raw == "shell":
            return {"kind": "shell"}
        if raw == "canary":
            raw = {"kind": "python", "packages": list(presets.get("data") or []), "canary": True}
        elif raw in presets:
            return {"kind": "python", "python": PYTHON, "packages": list(presets[raw]), "extra_platform_tags": []}
        else:
            raise ValueError(f"pack: нет пресета «{raw}» (есть {', '.join(sorted(presets)) or 'ничего'})")
    if not isinstance(raw, dict):
        raise ValueError("pack: строка или объект")
    if raw.get("hash"):
        h = _str(raw["hash"], "pack.hash")
        if not re.fullmatch(r"[0-9a-f]{64}", h):
            raise ValueError("pack.hash: 64 hex")
        return {"kind": "hash", "hash": h}
    kind = raw.get("kind") or "python"
    if kind == "shell":
        return {"kind": "shell"}
    if kind != "python":
        raise ValueError(f"pack.kind {kind!r}: в фазе 2 только python, shell и {{hash}}")
    pk = _strs(raw.get("packages"), "pack.packages")
    if not pk:
        raise ValueError("pack.packages пуст")
    d = {"kind": "python", "python": _str(raw.get("python"), "pack.python", PYTHON), "packages": pk,
         "extra_platform_tags": _strs(raw.get("extra_platform_tags"), "pack.extra_platform_tags")}
    if raw.get("canary"):
        d["canary"] = True
    return d


def normalize(raw: dict, presets: dict, project: str | None = None) -> dict:
    """
    Из того, что написал агент, — полная спецификация с умолчаниями. Ошибка —
    ValueError с текстом, который агент прочитает и поправит.
    """
    if not isinstance(raw, dict):
        raise ValueError("спецификация: нужен объект")
    pack = _pack(raw.get("pack"), presets)
    shell = pack["kind"] == "shell"
    run = raw.get("run") or {}
    if not isinstance(run, dict):
        raise ValueError("run: нужен объект")
    cmd = run.get("cmd")
    if isinstance(cmd, str):
        cmd = [cmd]
    cmd = _strs(cmd, "run.cmd")
    if not cmd or not cmd[0].strip():
        raise ValueError("run.cmd пуст")
    if shell and len(cmd) > 1:
        cmd = [" ".join(cmd)]
    cwd = _str(run.get("cwd"), "run.cwd", ".") or "."
    if not shell and (cwd.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", cwd) or ".." in cwd):
        raise ValueError("run.cwd: для набора — относительный путь внутри work/")
    env = run.get("env") or {}
    if not isinstance(env, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items()):
        raise ValueError("run.env: строки → строки")

    ws = raw.get("workspace") or {}
    if not isinstance(ws, dict):
        raise ValueError("workspace: нужен объект")
    mode = ws.get("mode") or ("none" if shell or not project else "snapshot")
    if mode not in WORKSPACE_MODES:
        raise ValueError(f"workspace.mode: {mode!r}, а бывают {', '.join(WORKSPACE_MODES)}")
    roots = ws.get("roots")
    if roots is None:
        roots = [{"path": project}] if (mode == "snapshot" and project) else []
    if not isinstance(roots, list):
        raise ValueError("workspace.roots: список")
    norm_roots = []
    for r in roots:
        if not isinstance(r, dict) or not r.get("path"):
            raise ValueError("workspace.roots[]: нужен path")
        norm_roots.append({"path": str(r["path"]), "include": _strs(r.get("include"), "include") or ["**"],
                           "exclude": _strs(r.get("exclude"), "exclude") if r.get("exclude") is not None else list(DEFAULT_EXCLUDE)})
    if mode == "snapshot" and not norm_roots:
        raise ValueError("workspace.mode=snapshot без roots и без проекта: нечего снимать")
    files = []
    for f in ws.get("files") or []:
        if not isinstance(f, dict) or not f.get("path") or not isinstance(f.get("text", ""), str):
            raise ValueError("workspace.files[]: {path, text}")
        p = str(f["path"]).replace("\\", "/")
        if p.startswith("/") or ".." in p or re.match(r"^[A-Za-z]:", p):
            raise ValueError(f"workspace.files: {p} вне work/")
        files.append({"path": p, "text": f.get("text", "")})

    st = raw.get("storage") or {}
    prefer = st.get("prefer") or "disk"
    if prefer not in STORAGE:
        raise ValueError("storage.prefer: disk или ram")
    net = raw.get("network") or {}
    nmode = net.get("mode") or ("full" if shell else "none")
    if nmode not in NETWORK_MODES:
        raise ValueError(f"network.mode: {nmode!r}, а бывают {', '.join(NETWORK_MODES)}")
    if shell and nmode != "full":
        raise ValueError("network.mode: для shell только full")
    allow = _strs(net.get("allow"), "network.allow")
    if nmode == "allow" and not allow:
        raise ValueError("network.mode=allow без списка хостов")
    lim = raw.get("limits") or {}
    limits = {"cpu_percent": _int(lim.get("cpu_percent"), "limits.cpu_percent", 50, 1, 100),
              "mem_mb": _int(lim.get("mem_mb"), "limits.mem_mb", 4096, 256),
              "timeout_s": _int(lim.get("timeout_s"), "limits.timeout_s", 3600, 1, 86400),
              "disk_mb": _int(lim.get("disk_mb"), "limits.disk_mb", 10240, 1),
              "gpu": bool(lim.get("gpu", False))}
    pol = raw.get("politeness") or {}
    art = raw.get("artifacts") or {}
    globs = _strs(art.get("globs"), "artifacts.globs") if art.get("globs") is not None else ["out/**"]
    pl = raw.get("placement") or {}
    placement = {"node": _str(pl.get("node"), "placement.node") or None,
                 "platform": _str(pl.get("platform"), "placement.platform") or None,
                 "roles": _strs(pl.get("roles"), "placement.roles"),
                 "min_score": _int(pl.get("min_score"), "placement.min_score", 0),
                 "require": _strs(pl.get("require"), "placement.require")}
    return {
        "name": _str(raw.get("name"), "name").strip()[:120],
        "pack": pack,
        "run": {"cmd": cmd, "shell": shell, "cwd": cwd, "env": dict(env)},
        "secrets": _strs(raw.get("secrets"), "secrets"),
        "workspace": {"mode": mode, "roots": norm_roots, "files": files,
                      "max_mb": _int(ws.get("max_mb"), "workspace.max_mb", 512, 1)},
        "storage": {"prefer": prefer, "size_mb": _int(st.get("size_mb"), "storage.size_mb", 0)},
        "network": {"mode": nmode, "allow": allow},
        "limits": limits,
        "politeness": {"preemptible": bool(pol.get("preemptible", True))},
        "artifacts": {"globs": globs, "max_mb": _int(art.get("max_mb"), "artifacts.max_mb", 512, 1),
                      "stream": _strs(art.get("stream"), "artifacts.stream")},
        "placement": placement,
    }


def wire(spec: dict, job_id: str, bundle: dict | None, log_pos: int = 0) -> dict:
    """Проводная форма для узла: без корней снимка, секретов и размещения."""
    pack = spec["pack"]
    if pack["kind"] == "shell":
        wpack = {"kind": "shell"}
    else:
        if not bundle:
            raise ValueError("для набора нужен собранный bundle")
        m = bundle.get("manifest") or {}
        wpack = {"kind": "bundle", "hash": bundle["hash"], "target": m.get("target") or "",
                 "size": int(bundle.get("size") or 0), "sha256": m.get("sha256") or "",
                 "archive": m.get("archive") or "bundle.zip"}
    return {
        "id": job_id, "name": spec.get("name") or job_id[:8],
        "pack": wpack,
        "run": dict(spec["run"]),
        "workspace": {"mode": spec["workspace"]["mode"], "size": 0},
        "files": list(spec["workspace"].get("files") or []),
        "storage": dict(spec["storage"]),
        "network": dict(spec["network"]),
        "limits": dict(spec["limits"]),
        "politeness": dict(spec["politeness"]),
        "artifacts": dict(spec["artifacts"]),
        "log_pos": int(log_pos),
    }


def canary_raw(node_name: str) -> dict:
    """Канареечная задача: набор data и нагрузка из пробы, под потолком CPU 50 %."""
    return {"name": "канарейка", "pack": "canary", "run": {"cmd": ["python", "workload.py"]},
            "workspace": {"mode": "none"}, "network": {"mode": "none"},
            "limits": {"cpu_percent": 50, "mem_mb": 3072, "timeout_s": 900, "disk_mb": 2048},
            "politeness": {"preemptible": False}, "artifacts": {"globs": []},
            "placement": {"node": node_name}}
