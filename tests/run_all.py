#!/usr/bin/env python3
"""
tests/run_all.py — базовая проверка синтаксиса .lua файлов Star Conflict.
Запускается, если LuaJIT недоступен.
Проверяет баланс скобок/фигурных скобок вне строковых литералов.
"""
import os
import re
import sys

LUA_FILES = [
    "data/ui/scripts/windows/modpanelwnd.lua",
    "data/ui/scripts/work/gameobjects/chat.lua",
    "cloud/data/default_platform_config.lua",
    "data/gamedata/mod_server_cfg.lua",
    "data/gamedata/shared/lobby_settings.lua",
    "tests/test_04_mods_and_gameplay.lua",
    "tests/run_all.lua",
]

def check_lua_syntax(path):
    """Возвращает (ok, error_msg) — базовая проверка скобок."""
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()

    depth_curly = 0
    depth_paren = 0
    depth_square = 0
    lines = content.split("\n")
    for i, line in enumerate(lines, 1):
        in_str = False
        for ch in line:
            if ch == '"' and not in_str:
                in_str = True
            elif ch == '"' and in_str:
                in_str = False
        if not in_str:
            for ch in line:
                if ch == '{': depth_curly += 1
                elif ch == '}': depth_curly -= 1
                elif ch == '(': depth_paren += 1
                elif ch == ')': depth_paren -= 1
                elif ch == '[': depth_square += 1
                elif ch == ']': depth_square -= 1
        if depth_curly < 0 or depth_paren < 0 or depth_square < 0:
            return False, f"line {i}: negative bracket depth ({line.rstrip()[:80]})"
    if depth_curly != 0:
        return False, f"unclosed curly braces: depth={depth_curly}"
    if depth_paren != 0:
        return False, f"unclosed parens: depth={depth_paren}"
    if depth_square != 0:
        return False, f"unclosed square brackets: depth={depth_square}"
    return True, None

def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.chdir(root)
    failed = 0
    for f in LUA_FILES:
        path = os.path.join(root, f)
        if not os.path.exists(path):
            print(f"SKIP  {f} (not found)")
            continue
        ok, err = check_lua_syntax(path)
        if ok:
            print(f"OK    {f}")
        else:
            print(f"FAIL  {f}: {err}")
            failed += 1
    print()
    if failed == 0:
        print("ALL LUA SYNTAX CHECKS PASSED")
    else:
        print(f"{failed} FILE(S) FAILED SYNTAX CHECK")
    sys.exit(1 if failed else 0)

if __name__ == "__main__":
    main()
