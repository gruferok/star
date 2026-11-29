#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_suite.py
===================
Обёртка над юнит-тестами Star Conflict для запуска через pytest.

Позволяет запускать тот же набор тестов L1-L4, что и
``./tools/luajit/luajit tests/run_all.lua``, но из экосистемы Python/pytest.

Использование:
    pytest tests/test_suite.py                 # все тесты
    pytest tests/test_suite.py -k syntax       # только подходящие по имени
    python tests/test_suite.py                 # прямой запуск (без pytest)

Требуется: собранный бинарник tools/luajit/luajit.
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(ROOT)
LUAJIT = os.path.join(REPO_ROOT, "tools", "luajit", "luajit")
RUN_ALL = os.path.join(ROOT, "run_all.lua")


def _run_luajit_tests(filter_name=None):
    """Запускает tests/run_all.lua через luajit и возвращает (rc, stdout)."""
    if not os.path.exists(LUAJIT):
        raise RuntimeError("luajit не найден: %s (соберите tools/luajit/)" % LUAJIT)
    cmd = [LUAJIT, RUN_ALL]
    if filter_name:
        cmd.append(filter_name)
    proc = subprocess.run(
        cmd,
        cwd=REPO_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return proc.returncode, proc.stdout


def test_all_lua_tests():
    """Все юнит-тесты L1-L4 должны проходить на 100%."""
    rc, output = _run_luajit_tests()
    # Вывод полезен при падении — печатаем его в отчёт pytest.
    sys.stdout.write(output)
    sys.stdout.flush()
    assert rc == 0, "юнит-тесты Lua (tests/run_all.lua) завершились с ошибкой:\n" + output


def test_lua_tests_l1_syntax():
    """L1 — Syntax & Encoding: парсинг всех .lua-файлов."""
    rc, output = _run_luajit_tests("test_01_syntax")
    sys.stdout.write(output)
    sys.stdout.flush()
    assert rc == 0, "L1 тесты не прошли:\n" + output


def test_lua_tests_l2_defs():
    """L2 — Def Graph & Data Integrity."""
    rc, output = _run_luajit_tests("test_02_defs_and_inheritance")
    sys.stdout.write(output)
    sys.stdout.flush()
    assert rc == 0, "L2 тесты не прошли:\n" + output


def test_lua_tests_l3_server_mm():
    """L3 — Server & Matchmaking Configs."""
    rc, output = _run_luajit_tests("test_03_server_and_mm")
    sys.stdout.write(output)
    sys.stdout.flush()
    assert rc == 0, "L3 тесты не прошли:\n" + output


def test_lua_tests_l4_mods():
    """L4 — Gameplay Settings & Mod Overrides."""
    rc, output = _run_luajit_tests("test_04_mods_and_gameplay")
    sys.stdout.write(output)
    sys.stdout.flush()
    assert rc == 0, "L4 тесты не прошли:\n" + output


if __name__ == "__main__":
    # Прямой запуск без pytest: прогоняет все тесты и выходит с кодом rc.
    rc, output = _run_luajit_tests()
    print(output)
    sys.exit(rc)
