import sys
from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_core.tools import StructuredTool, ToolException
from langgraph.graph import StateGraph, START, MessagesState
from langgraph.prebuilt import ToolNode, tools_condition

from mcp_client import MCPClient

load_dotenv()
MODEL = "claude-sonnet-5-5"  # same as loop_langgraph.py


def mcp_to_langchain(client, t):
    """Wrap one MCP tool (from tools/list) as a LangChain tool."""
    def run(**kwargs):
        res = client.call_tool(t["name"], kwargs)
        text = "\n".join(c.get("text", "") for c in res.get("content", []))
        if res.get("isError"):
            raise ToolException(text)
        return text

    return StructuredTool.from_function(
        func=run,
        name=t["name"],
        description=t.get("description", ""),
        args_schema=t["inputSchema"],   # JSON Schema straight from the server
        handle_tool_error=True,         # isError goes back to Claude, not a crash
    )


client = MCPClient([sys.executable, "week2-tools-mcp/mcp_server_sdk.py"])
print("connected to", client.start()["serverInfo"])
tools = [mcp_to_langchain(client, t) for t in client.list_tools()]
print("tools:", [t.name for t in tools])

model = ChatAnthropic(model=MODEL).bind_tools(tools)


def agent(state: MessagesState):
    return {"messages": [model.invoke(state["messages"])]}


g = StateGraph(MessagesState)
g.add_node("agent", agent)
g.add_node("tools", ToolNode(tools))
g.add_edge(START, "agent")
g.add_conditional_edges("agent", tools_condition)
g.add_edge("tools", "agent")
app = g.compile()

try:
    while (q := input("you: ").strip()) not in ("", "quit"):
        out = app.invoke({"messages": [("user", q)]}, {"recursion_limit": 10})
        print(out["messages"][-1].content)
finally:
    client.close()