from typing import Literal
import json
import anthropic
import httpx
from anthropic import beta_tool
from dotenv import load_dotenv

load_dotenv()
client = anthropic.Anthropic()

@beta_tool
def count_trials(condition: str, status: Literal["COMPLETED", "TERMINATED", "RECRUITING"]) -> str:
    """Count studies on ClinicalTrials.gov for a condition and status. Use for any question about how many trials exist.

    Args:
        condition: Disease or condition, e.g. Alzheimer Disease.
        status: Trial status.
    """
    r = httpx.get(
        "https://clinicaltrials.gov/api/v2/studies",
        params={"query.cond": condition, "filter.overallStatus": status,
                "countTotal": "true", "pageSize": 1},
        timeout=30,
    )
    r.raise_for_status()
    return json.dumps({"condition": condition, "status": status, "count": r.json()["totalCount"]})

runner = client.beta.messages.tool_runner(
    model="claude-sonnet-5-5",
    max_tokens=2048,
    tools=[count_trials],
    messages=[{"role": "user", "content": input("you: ")}],
)

for step, msg in enumerate(runner, 1):  # one message per API call
    for b in msg.content:
        if b.type == "text" and b.text.strip():
            print(f"\nclaude: {b.text}")
        elif b.type == "tool_use":
            print(f"  -> tool: {b.name}({b.input})")
    print(f"[step {step} | stop={msg.stop_reason} | in={msg.usage.input_tokens} out={msg.usage.output_tokens}]")