from typing import Literal

import httpx
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("trials-sdk")


@mcp.tool()
def count_trials(condition: str, status: Literal["COMPLETED", "TERMINATED", "RECRUITING"]) -> dict:
    """Count studies on ClinicalTrials.gov for a condition and status. Use for any question about how many trials exist.

    Args:
        condition: Disease or condition, e.g. Alzheimer Disease.
        status: Trial status.
    """
    r = httpx.get(
        "https://clinicaltrials.gov/api/v2/studies",
        params={"query.cond": condition, "filter.overallStatus": status,
                "countTotal": "true", "pageSize": 1},
        headers={"User-Agent": "trial-agents-lab/0.1"},
        timeout=30,
    )
    r.raise_for_status()
    return {"condition": condition, "status": status, "count": r.json()["totalCount"]}


if __name__ == "__main__":
    mcp.run()  # stdio by default