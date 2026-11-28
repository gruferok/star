import sys
import os
from pathlib import Path

# Fix encoding for Windows console
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

sys.path.insert(0, str(Path("mcp").resolve()))
import agent_arena_mcp as aa

task_desc = "Разработать надежный, быстрый и безопасный парсер конфигураций в формате JSON и YAML с поддержкой автодополнения и валидации схемы."

print("=== ИНИЦИАЛИЗАЦИЯ АРЕНЫ НА 5 АГЕНТОВ ===")
res = aa.t_init({"task": task_desc, "agents": 5, "seed": 777})
print(res)

state = aa.load_state()

print("\n=== ИЗНАЧАЛЬНО ПРЕДЛОЖЕННЫЕ ИДЕИ И КАРТОЧКИ АГЕНТОВ ===")
for aid, info in sorted(state["agents"].items()):
    card = info["card"]
    print(f"\n[Агент {aid}]")
    print(f"  • Резонирование (Reasoning): {card['reasoning']['name']} — {card['reasoning']['how']}")
    print(f"  • Рабочий процесс (Workflow): {card['workflow']['name']} — {card['workflow']['how']}")
    print(f"  • Стратегия (Strategy): {card['strategy']['name']} — {card['strategy']['how']}")

print("\n=== ХОД ТУРНИРА (ПОРАУНДОВО) ===")
while not state["champion"]:
    rd = aa.current_round(state)
    if not rd:
        break
    print(f"\n--- Раунд {rd['n']} ---")
    print(f"Живые агенты: {rd['alive']}")
    if rd['bye']:
        print(f"Бай (автопроход): {rd['bye']}")

    for m in rd['matches']:
        ra = state['agents'][m['a']]['card']['reasoning']['name']
        rb = state['agents'][m['b']]['card']['reasoning']['name']
        print(f"Матч {m['id']}: {m['a']} ({ra}) vs {m['b']} ({rb})")
        winner = m['a']
        reason = f"Агент {m['a']} победил в матче {m['id']} по совокупности критериев."
        aa.record(state, m['id'], winner, reason=reason, source="simulation")
        print(f"  -> Победитель матча: {winner} ({reason})")

    survivors = aa.advance(state)
    aa.save_state(state)
    print(f"Раунд {rd['n']} завершен. Прошли в следующий этап: {survivors}")
    state = aa.load_state()

print("\n" + "="*50)
winner_msg = aa.t_winner({})
winner_msg = winner_msg.replace("🏆", "[ЧЕМПИОН]")
print(winner_msg)
print("="*50)
