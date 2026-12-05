import json
import os
import httpx
from dotenv import load_dotenv

load_dotenv()
URL = "https://api.anthropic.com/v1/messages"
HEADERS = {
    "x-api-key": os.environ["ANTHROPIC_API_KEY"],
    "anthropic-version": "2023-06-01",
    "content-type": "application/json",
}
MODEL = "claude-sonnet-5-5"
MAX_CALLS = 10

TOOLS = [{
    "name": "count_trials",
    "description": "Count studies on ClinicalTrials.gov for a condition and status. Use for any question about how many trials exist.",
    "input_schema": {
        "type": "object",
        "properties": {
            "condition": {"type": "string", "description": "Disease or condition, e.g. Alzheimer Disease"},
            "status": {"type": "string", "enum": ["COMPLETED", "TERMINATED", "RECRUITING"]},
        },
        "required": ["condition", "status"],
    },
}]


def count_trials(condition, status):
    r = httpx.get(
        "https://clinicaltrials.gov/api/v2/studies",
        params={"query.cond": condition, "filter.overallStatus": status,
                "countTotal": "true", "pageSize": 1},
        timeout=30,
    )
    r.raise_for_status()
    return {"condition": condition, "status": status, "count": r.json()["totalCount"]}


TOOL_FUNCS = {"count_trials": count_trials}


def call_claude(messages):
    body = {"model": MODEL, "max_tokens": 2048, "tools": TOOLS, "messages": messages}
    r = httpx.post(URL, headers=HEADERS, json=body, timeout=60)
    if r.status_code >= 400:
        print(r.text)
    r.raise_for_status()
    return r.json()


def run_tool(block):
    # Your code runs the tool. Claude only asked for it.
    try:
        result = TOOL_FUNCS[block["name"]](**block["input"])
        return {"type": "tool_result", "tool_use_id": block["id"], "content": json.dumps(result)}
    except Exception as e:
        return {"type": "tool_result", "tool_use_id": block["id"],
                "content": f"Error: {e}", "is_error": True}


messages = [{"role": "user", "content": input("you: ")}]

for step in range(1, MAX_CALLS + 1):
    resp = call_claude(messages)
    u = resp["usage"]
    for b in resp["content"]:
        if b["type"] == "text" and b["text"].strip():
            print(f"\nclaude: {b['text']}")
        elif b["type"] == "tool_use":
            print(f"  -> tool: {b['name']}({b['input']})")
    print(f"[step {step} | stop={resp['stop_reason']} | in={u['input_tokens']} out={u['output_tokens']}]")

    messages.append({"role": "assistant", "content": resp["content"]})

    if resp["stop_reason"] == "tool_use":
        results = [run_tool(b) for b in resp["content"] if b["type"] == "tool_use"]
        messages.append({"role": "user", "content": results})  # all results, one message
        continue  # back to Claude, no human input

    nxt = input("\nyou: ")
    if nxt.strip().lower() == "quit":
        break
    messages.append({"role": "user", "content": nxt})
else:
    print("hit the call cap, stopping")