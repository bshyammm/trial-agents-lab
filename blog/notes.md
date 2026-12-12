# Notes for the blog

## Week 1: one agent, four ways
- The model never runs the tool. It asks; my code runs it and sends the result back.
- Typing "ok go ahead" after a tool_use gave a 400: every tool_use needs a tool_result with the same id in the next user message.
- Several tool calls in one step means one user message holding all the results.
- The SDK retries API calls, not my tool. Tool retries belong in my code.
- Deleting the tool docstring changed nothing on one question. One run proves nothing; that's what evals are for.
- LangGraph: StateGraph is the blueprint, state carries the messages, the add_messages reducer does my append.

## Week 2: MCP (Model Context Protocol), Dec 12

**Why:** a tool written once, usable by any agent (my LangGraph chat, Claude Desktop, a TypeScript agent) without copying code.

**Three players**
- Claude: only *requests* a tool (tool_use). Never talks to the server.
- MCP client (my agent): translates tool_use -> tools/call, and the reply -> tool_result for Claude.
- MCP server: owns and *runs* the tool (calls ClinicalTrials.gov).

**What they agree on**
- Transport: how bytes move. Local = server is a child process, messages on stdin/stdout. Remote = HTTP.
- Message format: JSON-RPC 2.0 (`jsonrpc`, `id`, `method`, `params` -> `result` or `error`).
- Methods:
  - `initialize` (+ `notifications/initialized`, no id, no reply): handshake, agree on protocol version and capabilities.
  - `tools/list`: name, description, inputSchema for each tool.
  - `tools/call`: name + arguments -> `content` list + `isError`.

**Two kinds of errors**
- Tool failed (API down, bad input): normal result with `isError: true`, so the model sees it and can adjust.
- Protocol broken (unknown method): JSON-RPC `error` (e.g. -32601 Method not found).

**Gotcha:** on stdio, stdout is the protocol channel. Logs go to stderr.

**Also learned today (quiz)**
- Crash after tool_use: checkpoint keeps the request and next node = tools. Resume with `graph.invoke(None, config)`.
- New user message on top of an unanswered tool_use -> API 400. Every tool_use needs its tool_result in the next turn. Fix: resume before appending.
- 8/8 eval = agreement with *my* gold (API count for my wording), not real-world truth. That's eval validity.
- Compaction keeps exact numbers *and* the query that produced them.

### MCP client startup and a tool call (loop_mcp.py)

1. Client launches the server as a child process (holds its stdin/stdout).
2. `initialize` -> server replies with protocolVersion, capabilities ("I have tools"), serverInfo. **No tool list here.**
3. `notifications/initialized` -> no id, no reply. Handshake done.
4. `tools/list` -> name, description, inputSchema per tool.
5. Convert for Claude: `inputSchema` -> `input_schema`. Tools are discovered at runtime, not hard-coded.
6. Loop: Claude returns tool_use -> client sends `tools/call` -> server runs the tool -> client wraps the reply as tool_result (isError -> is_error) -> back to Claude.

```mermaid
sequenceDiagram
    participant C as Claude
    participant A as Agent (MCP client)
    participant S as MCP server
    A->>S: spawn process (stdin/stdout)
    A->>S: initialize
    S-->>A: capabilities, serverInfo
    A->>S: notifications/initialized
    A->>S: tools/list
    S-->>A: tools + inputSchema
    A->>C: messages + tools (input_schema)
    C-->>A: tool_use count_trials
    A->>S: tools/call count_trials
    S->>S: calls ClinicalTrials.gov
    S-->>A: content + isError
    A->>C: tool_result
    C-->>A: final answer
```

TODO blog: use this diagram + the three-players visual in the Week 2 post.