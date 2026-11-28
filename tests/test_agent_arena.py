#!/usr/bin/env python3
import os
import sys
import shutil
from pathlib import Path

# Add mcp directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "mcp"))

import agent_arena_mcp as aa

def test_arena_workflow():
    print("Testing Agent Arena workflow...")

    # Clean up test dir if exists
    test_dir = ".arena_test"
    if os.path.exists(test_dir):
        shutil.rmtree(test_dir)

    aa.ROOT_DIR = test_dir

    # 1. Init
    init_res = aa.t_init({"task": "Build a robust JSON and YAML config parser", "agents": 4, "seed": 42})
    print("INIT:", init_res)
    assert "успешно инициализирована" in init_res

    # 2. Status
    status_res = aa.t_status({})
    print("STATUS:", status_res)
    assert "Всего агентов: 4" in status_res

    # 3. Pairings
    pairings_res = aa.t_pairings({})
    print("PAIRINGS:", pairings_res)
    assert "Раунд 1" in pairings_res

    # 4. Record matches in round 1
    state = aa.load_state()
    rd = aa.current_round(state)
    for m in rd["matches"]:
        rec_res = aa.t_record({"match_id": m["id"], "winner_id": m["a"], "reason": "Better code"})
        print(f"RECORD {m['id']}:", rec_res)

    # 5. Advance
    adv_res = aa.t_advance({})
    print("ADVANCE:", adv_res)

    # 6. Next round pairings / record / advance until champion
    state = aa.load_state()
    while not state["champion"]:
        rd = aa.current_round(state)
        if not rd:
            break
        for m in rd["matches"]:
            aa.t_record({"match_id": m["id"], "winner_id": m["a"], "reason": "Consistent"})
        aa.t_advance({})
        state = aa.load_state()

    # 7. Winner
    winner_res = aa.t_winner({})
    print("WINNER:", winner_res)
    assert "ЧЕМПИОН АРЕНЫ" in winner_res

    # Cleanup
    if os.path.exists(test_dir):
        shutil.rmtree(test_dir)
    print("Agent Arena workflow test PASSED successfully!")

if __name__ == "__main__":
    test_arena_workflow()
