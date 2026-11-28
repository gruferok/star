#!/usr/bin/env python3
import json
import subprocess
import sys
from pathlib import Path

def test_mcp_server():
    script = Path(__file__).resolve().parent.parent / "mcp" / "agent_arena_mcp.py"
    print(f"Spawning MCP server: {sys.executable} {script}")

    proc = subprocess.Popen(
        [sys.executable, str(script)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8"
    )

    def send_req(msg):
        proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line:
            return None
        return json.loads(line)

    try:
        # 1. Initialize
        init_req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {}
        }
        resp = send_req(init_req)
        print("INIT response:", json.dumps(resp, ensure_ascii=False, indent=2))
        assert resp and "result" in resp
        assert resp["result"]["serverInfo"]["name"] == "agent_arena"

        # 2. Tools List
        list_req = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/list",
            "params": {}
        }
        resp = send_req(list_req)
        print("TOOLS/LIST response:", json.dumps(resp, ensure_ascii=False, indent=2))
        assert resp and "result" in resp
        tools = resp["result"]["tools"]
        tool_names = [t["name"] for t in tools]
        print("Registered MCP tools:", tool_names)
        assert "agent_arena_init" in tool_names
        assert "agent_arena_status" in tool_names

        # 3. Tool Call: agent_arena_init
        call_req = {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "agent_arena_init",
                "arguments": {
                    "task": "Test MCP JSON-RPC arena task",
                    "agents": 4,
                    "seed": 123
                }
            }
        }
        resp = send_req(call_req)
        print("TOOLS/CALL (init) response:", json.dumps(resp, ensure_ascii=False, indent=2))
        assert resp and "result" in resp
        assert "успешно инициализирована" in resp["result"]["content"][0]["text"]

        # 4. Tool Call: agent_arena_status
        call_status = {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "agent_arena_status",
                "arguments": {}
            }
        }
        resp = send_req(call_status)
        print("TOOLS/CALL (status) response:", json.dumps(resp, ensure_ascii=False, indent=2))
        assert resp and "result" in resp
        assert "Всего агентов: 4" in resp["result"]["content"][0]["text"]

        print("SUCCESS: Agent Arena MCP JSON-RPC server is fully operational!")

    finally:
        proc.stdin.close()
        proc.terminate()
        proc.wait()

if __name__ == "__main__":
    test_mcp_server()
