#!/usr/bin/env python3
import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "mcp"))
import agent_arena_mcp as aa

if __name__ == "__main__":
    res = aa.t_init({"task": "Написать надежный парсер конфигураций JSON и YAML", "agents": 4, "seed": 42})
    print("Результат инициализации арены:")
    print(res)

    status = aa.t_status({})
    print("\nСтатус:")
    print(status)

    pairings = aa.t_pairings({})
    print("\nПары раунда:")
    print(pairings)
