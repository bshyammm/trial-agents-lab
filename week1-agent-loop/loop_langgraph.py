import json
import sqlite3
from typing import Literal

import httpx
from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_core.tools import tool
from langgraph.graph import StateGraph, MessagesState, START
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.checkpoint.sqlite import SqliteSaver

load_dotenv()
conn = sqlite3.connect("chat.db", check_same_thread=False)


@tool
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


TOOLS = [count_trials]
llm = ChatAnthropic(model="claude-sonnet-5-5", max_tokens=2048).bind_tools(TOOLS)


def agent(state: MessagesState):
    return {"messages": [llm.invoke(state["messages"])]}


g = StateGraph(MessagesState)
g.add_node("agent", agent)                         # = client.messages.create
g.add_node("tools", ToolNode(TOOLS))               # = run_tool
g.add_edge(START, "agent")
g.add_conditional_edges("agent", tools_condition)  # = if stop_reason == "tool_use"
g.add_edge("tools", "agent")                       # = continue

app = g.compile(checkpointer=SqliteSaver(conn))
config = {"configurable": {"thread_id": "1"}, "recursion_limit": 10}


def show(stream):
    for chunk in stream:
        for node, update in chunk.items():
            print(f"\n--- {node} ---")
            for m in (update or {}).get("messages", []):
                m.pretty_print()


while True:
    q = input("\nyou: ")
    if q.strip().lower() in ["exit", "quit"]:
        break

    if app.get_state(config).next == ("tools",):   # last run crashed mid-tool
        print("(finishing an unfinished tool call first)")
        show(app.stream(None, config, stream_mode="updates"))

    show(app.stream({"messages": [("user", q)]}, config, stream_mode="updates"))