import json
import sys

import httpx

TOOLS = [{
    "name": "count_trials",
    "description": "Count studies on ClinicalTrials.gov for a condition and status. "
                   "Use for any question about how many trials exist.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "condition": {"type": "string", "description": "Disease or condition, e.g. Alzheimer Disease."},
            "status": {"type": "string", "enum": ["COMPLETED", "TERMINATED", "RECRUITING"]},
        },
        "required": ["condition", "status"],
    },
}]


def count_trials(condition: str, status: str) -> int:
    r = httpx.get(
        "https://clinicaltrials.gov/api/v2/studies",
        params={"query.cond": condition, "filter.overallStatus": status,
                "countTotal": "true", "pageSize": 1},
        headers={"User-Agent": "trial-agents-lab/0.1"},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["totalCount"]


def handle(msg):
    method, params = msg.get("method"), msg.get("params", {})
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "trials-raw", "version": "0.1"}}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        if params.get("name") != "count_trials":
            return {"content": [{"type": "text", "text": f"Unknown tool {params.get('name')}"}], "isError": True}
        args = params.get("arguments", {})
        try:
            n = count_trials(args["condition"], args["status"])
            text = json.dumps({"condition": args["condition"], "status": args["status"], "count": n})
            return {"content": [{"type": "text", "text": text}], "isError": False}
        except Exception as e:  # tool failed: tell the model, don't crash
            return {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}
    raise LookupError(method)


for line in sys.stdin:
    msg = json.loads(line)
    print(f"<- {msg.get('method')}", file=sys.stderr)  # logs go to stderr only
    if "id" not in msg:  # a notification, e.g. notifications/initialized: no reply
        continue
    try:
        reply = {"jsonrpc": "2.0", "id": msg["id"], "result": handle(msg)}
    except LookupError:
        reply = {"jsonrpc": "2.0", "id": msg["id"],
                 "error": {"code": -32601, "message": f"Method not found: {msg.get('method')}"}}
    print(json.dumps(reply), flush=True)