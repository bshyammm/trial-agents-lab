import os, json, httpx
from dotenv import load_dotenv

load_dotenv()

resp = httpx.post(
    "https://api.anthropic.com/v1/messages",
    headers={
        "x-api-key": os.environ["ANTHROPIC_API_KEY"],
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    },
    json={
        "model": "claude-sonnet-5-5",
        "max_tokens": 300,
        "messages": [
            {"role": "user", "content": "In two sentences, why do clinical trials stop early for low accrual?"}
        ],
    },
    timeout=60,
)
print(resp.status_code)
print(json.dumps(resp.json(), indent=2))