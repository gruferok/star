import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path("mcp").resolve()))
import agent_arena_mcp as aa

# Инициализируем арену на 5 агентов
task_desc = "Разработать надежный, быстрый и безопасный парсер конфигураций в формате JSON и YAML с поддержкой автодополнения и валидации схемы."
res = aa.t_init({"task": task_desc, "agents": 5, "seed": 777})
print(res)

state = aa.load_state()
print("\n=== КАРТОЧКИ И ИДЕИ АГЕНТОВ (СТАРТОВЫЙ РАУНД 0) ===")
for aid, info in state["agents"].items():
    card = info["card"]
    print(f"\n[Агент {aid}]")
    print(f"  • Резонирование: {card['reasoning']['name']} — {card['reasoning']['how']}")
    print(f"  • Рабочий процесс: {card['workflow']['name']} — {card['workflow']['how']}")
    print(f"  • Стратегия: {card['strategy']['name']} — {card['strategy']['how']}")

print("\n=== ПАРЫ И ХОД ТУРНИРА ===")
pairings = aa.t_pairings({})
print(pairings)
