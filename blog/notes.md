# Notes for the blog

## Week 1: one agent, four ways
- The model never runs the tool. It asks; my code runs it and sends the result back.
- Typing "ok go ahead" after a tool_use gave a 400: every tool_use needs a tool_result with the same id in the next user message.
- Several tool calls in one step means one user message holding all the results.
- The SDK retries API calls, not my tool. Tool retries belong in my code.
- Deleting the tool docstring changed nothing on one question. One run proves nothing; that's what evals are for.
- LangGraph: StateGraph is the blueprint, state carries the messages, the add_messages reducer does my append.