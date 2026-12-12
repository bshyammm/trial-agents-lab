import json
import subprocess
import sys

import anthropic
from dotenv import load_dotenv

load_dotenv()


class MCPClient:
    """Minimal stdio MCP client: one request at a time."""

    def __init__(self, cmd):
        # server's stdin/stdout are our pipes; its stderr goes to our terminal
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.next_id = 0

    def _send(self, msg):
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def request(self, method, params=None):
        self.next_id += 1
        self._send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params or {}})
        reply = json.loads(self.proc.stdout.readline())
        if "error" in reply:
            raise RuntimeError(reply["error"])
        return reply["result"]

    def notify(self, method):
        self._send({"jsonrpc": "2.0", "method": method})

    def start(self):
        info = self.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                           "clientInfo": {"name": "trial-loop", "version": "0.1"}})
        self.notify("notifications/initialized")
        return info

    def list_tools(self):
        return self.request("tools/list")["tools"]

    def call_tool(self, name, arguments):
        return self.request("tools/call", {"name": name, "arguments": arguments})

    def close(self):
        self.proc.stdin.close()
        self.proc.wait()


client = anthropic.Anthropic()
mcp = MCPClient([sys.executable, "week2-tools-mcp/mcp_server_raw.py"])
print("connected to", mcp.start()["serverInfo"])

# MCP tool -> Anthropic tool: only the schema key name differs
tools = [{"name": t["name"], "description": t.get("description", ""), "input_schema": t["inputSchema"]}
         for t in mcp.list_tools()]

messages = [{"role": "user", "content": input("you: ")}]
for _ in range(10):
    resp = client.messages.create(model="claude-sonnet-5-5", max_tokens=2048, tools=tools, messages=messages)
    messages.append({"role": "assistant", "content": resp.content})
    if resp.stop_reason != "tool_use":
        print("".join(b.text for b in resp.content if b.type == "text"))
        break
    results = []
    for b in resp.content:
        if b.type == "tool_use":
            r = mcp.call_tool(b.name, b.input)  # the server runs the tool, not us
            text = "".join(c["text"] for c in r["content"] if c["type"] == "text")
            results.append({"type": "tool_result", "tool_use_id": b.id,
                            "content": text, "is_error": r.get("isError", False)})
    messages.append({"role": "user", "content": results})

mcp.close()