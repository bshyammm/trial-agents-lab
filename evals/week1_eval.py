import json, os, re
from datetime import date
from pathlib import Path
import anthropic, httpx
from dotenv import load_dotenv
import time
from functools import lru_cache

load_dotenv()
MODEL = os.getenv("EVAL_MODEL", "claude-sonnet-5-5")
NO_DOCS = os.getenv("NO_DOCS") == "1"
client = anthropic.Anthropic()

ALIASES = {
    "alzheimer's disease": "Alzheimer Disease",
    "alzheimers disease": "Alzheimer Disease",
    "alzheimer's": "Alzheimer Disease",
    "nsclc": "Non-Small Cell Lung Cancer",
    "non-small cell lung cancer": "Non-Small Cell Lung Cancer",
    "obesity": "Obesity",
}

def normalize(condition: str) -> str:
    return ALIASES.get(condition.strip().lower(), condition)

@lru_cache(maxsize=None)
def count_trials(condition: str, status: str) -> int:
    condition = normalize(condition)
    for attempt in range(5):
        r = httpx.get(
            "https://clinicaltrials.gov/api/v2/studies",
            params={"query.cond": condition, "filter.overallStatus": status,
                    "countTotal": "true", "pageSize": 1},
            headers={"User-Agent": "trial-agents-lab/0.1"},
            timeout=30,
        )
        if r.status_code == 429:
            try:
                wait = int(r.headers.get("Retry-After", ""))
            except ValueError:
                wait = 2 ** attempt * 2
            print(f"  rate limited, waiting {wait}s")
            time.sleep(wait)
            continue
        r.raise_for_status()
        time.sleep(1.5)
        return r.json()["totalCount"]
    raise RuntimeError("ClinicalTrials.gov still rate-limiting after 5 tries")

TOOL = {
    "name": "count_trials",
    "description": "Count studies on ClinicalTrials.gov for a condition and status. Use for any question about how many trials exist.",
    "input_schema": {
        "type": "object",
        "properties": {
            "condition": {"type": "string", "description": "Disease or condition, e.g. Alzheimer Disease."},
            "status": {"type": "string", "enum": ["COMPLETED", "TERMINATED", "RECRUITING"], "description": "Trial status."},
        },
        "required": ["condition", "status"],
    },
}
if NO_DOCS:
    TOOL = {**TOOL, "description": ""}
    for p in TOOL["input_schema"]["properties"].values():
        p.pop("description", None)

AD, NSCLC, OB = "Alzheimer Disease", "Non-Small Cell Lung Cancer", "Obesity"
CASES = [
    {"id": "plain_ad_term",  "q": "How many Alzheimer's disease trials were terminated?", "gold": [(AD, "TERMINATED")]},
    {"id": "vague_cut",      "q": "How many NSCLC studies were cut short?", "gold": [(NSCLC, "TERMINATED")]},
    {"id": "vague_finished", "q": "How many obesity trials have finished?", "gold": [(OB, "COMPLETED")]},
    {"id": "vague_now",      "q": "How many non-small cell lung cancer trials are enrolling patients right now?", "gold": [(NSCLC, "RECRUITING")]},
    {"id": "abbrev_ad",      "q": "How many AD trials completed?", "gold": [(AD, "COMPLETED")]},
    {"id": "compare",        "q": "Which has more terminated trials, Alzheimer's or NSCLC? Give both numbers.", "gold": [(AD, "TERMINATED"), (NSCLC, "TERMINATED")]},
    {"id": "two_status",     "q": "Give me completed and terminated counts for obesity.", "gold": [(OB, "COMPLETED"), (OB, "TERMINATED")]},
    {"id": "ratio",          "q": "Of Alzheimer's trials that ended, what share were terminated rather than completed? Show the counts.", "gold": [(AD, "COMPLETED"), (AD, "TERMINATED")]},
]

def run_agent(question, max_calls=8):
    msgs = [{"role": "user", "content": question}]
    calls = []
    for _ in range(max_calls):
        r = client.messages.create(model=MODEL, max_tokens=1024, tools=[TOOL], messages=msgs)
        msgs.append({"role": "assistant", "content": r.content})
        if r.stop_reason != "tool_use":
            return "".join(b.text for b in r.content if b.type == "text"), calls
        results = []
        for b in r.content:
            if b.type != "tool_use":
                continue
            calls.append(b.input)
            try:
                out, err = json.dumps({"count": count_trials(**b.input)}), False
            except Exception as e:
                out, err = f"{type(e).__name__}: {e}", True
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": out, "is_error": err})
        msgs.append({"role": "user", "content": results})
    return "[hit call cap]", calls

def numbers_in(text):
    return {int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", text)}

gold_counts = {pair: count_trials(*pair) for c in CASES for pair in c["gold"]}

rows = []
for c in CASES:
    answer, calls = run_agent(c["q"])
    want = [gold_counts[p] for p in c["gold"]]
    found = numbers_in(answer)
    answer_ok = all(n in found for n in want)
    statuses = {call.get("status") for call in calls}
    tool_ok = all(s in statuses for _, s in c["gold"])
    rows.append({"id": c["id"], "answer_ok": answer_ok, "tool_ok": tool_ok,
                 "want": want, "calls": calls, "answer": answer})
    print(f"{c['id']:16} answer={'PASS' if answer_ok else 'FAIL'}  tool={'PASS' if tool_ok else 'FAIL'}  want={want}  calls={calls}")

n = len(rows)
print(f"\n{MODEL} docs={'off' if NO_DOCS else 'on'}: "
      f"answer {sum(r['answer_ok'] for r in rows)}/{n}, tool {sum(r['tool_ok'] for r in rows)}/{n}")

out = Path("evals/results")
out.mkdir(parents=True, exist_ok=True)
fname = out / f"week1_{MODEL}_{'nodocs' if NO_DOCS else 'docs'}_{date.today()}.jsonl"
fname.write_text("\n".join(json.dumps(r) for r in rows))
print(f"saved {fname}")