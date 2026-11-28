import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path("mcp").resolve()))
import agent_arena_mcp as aa

res = aa.t_init({"task": "Написать надежный парсер конфигураций JSON и YAML", "agents": 4, "seed": 42})
print("INIT:", res)

status = aa.t_status({})
print("STATUS:", status)

pairings = aa.t_pairings({})
print("PAIRINGS:", pairings)
