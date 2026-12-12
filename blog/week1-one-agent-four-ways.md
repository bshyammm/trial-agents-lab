# One agent, four ways: what each layer hides

*December 11, 2026*

I build agents at work on managed platforms. They work, but a lot of the plumbing is hidden from me. So over the holidays I'm learning agents from the bottom up, in the open, using public clinical trial data. Week 1 had one rule: build each piece by hand first, then rebuild it with a library and see what the library is doing for me.

All the code is in [trial-agents-lab](https://github.com/bshyammm/trial-agents-lab) under week1-agent-loop and evals.

## The task

One tool, `count_trials(condition, status)`, which asks the ClinicalTrials.gov API how many studies match. Questions like "How many Alzheimer's trials were terminated?" or "Which has more terminated trials, Alzheimer's or NSCLC?"

Small on purpose. A tiny tool makes it easy to see what the agent is doing.

## Build 1: a raw loop on the API

The whole agent is a loop around one API call:

1. Send the messages and the tool definition to Claude.
2. If `stop_reason` is `tool_use`, run the tool in my code, send the results back, and go again.
3. Otherwise, print the answer and stop.

Three things I got wrong at first:

- **The model never runs the tool.** It asks for a call with arguments. My code runs it and reports back. I said "Claude will make the call" more than once before this stuck.
- **Every `tool_use` needs its `tool_result`.** I typed "ok go ahead" after a tool request and got a 400. The next user message has to answer each tool request by its id.
- **All results go back in one message.** If Claude asks for two tools in one step, both results go in the same user turn.

## Build 2: the SDK

Same loop, but with typed objects instead of raw JSON. The SDK also retries failed API calls. It does not retry my tool. When ClinicalTrials.gov rate-limited me later in the week with a 429, the retry had to be in my own `count_trials`. Knowing which retries are yours is a real design decision.

## Build 3: the Tool Runner

With `@beta_tool`, the SDK builds the tool's schema from my type hints and docstring and runs the loop for me. The loop I wrote by hand disappears into one call. That's convenient, and it's exactly why building it by hand first mattered: I know what's inside it.

## Build 4: LangGraph

LangGraph draws the same loop as a graph:

```mermaid
flowchart TD
    START([START]) --> agent["agent: calls Claude"]
    agent --> check{"tools_condition: any tool calls?"}
    check -- yes --> tools["tools: runs the tools"]
    tools -- results back --> agent
    check -- no --> END([END])
```

Each piece maps back to my loop:

| My loop | LangGraph |
|---|---|
| `client.messages.create` | `agent` node |
| `run_tool` | `tools` node (`ToolNode`) |
| `if stop_reason == "tool_use"` | `tools_condition` edge |
| `continue` | edge from `tools` back to `agent` |
| my `messages` list | `MessagesState` with the `add_messages` reducer |
| `MAX_CALLS` | `recursion_limit` |

The graph handles one turn. To make it a chat, I added a checkpointer, which saves the state under a `thread_id` and loads it back on the next turn. `MemorySaver` keeps it in memory and loses it when the script exits. `SqliteSaver` writes it to disk.

That's short-term memory: one conversation's history. Long-term memory is something else: facts that carry across conversations, kept in a separate store. And when a thread grows too long, the fix is compaction on the thread itself: summarize older turns, keep recent turns and exact numbers word for word, and never cut between a tool request and its result.

## The eval: one line, five failures

In the Tool Runner build I deleted the tool's docstring, asked one question, and got the same answer. Did the docstring matter? One run can't say.

So I built a small eval: 8 questions, from plain ("How many Alzheimer's disease trials were terminated?") to vague ("cut short", "enrolling now") to ambiguous ("AD"). The correct answers come straight from the API in code, never from the agent. Each answer is scored on whether the right counts appear and whether the tool was called with the right status.

| Version | Answers right | Right status |
|---|---|---|
| With descriptions | 8/8 | 8/8 |
| Without descriptions | 3/8 | 8/8 |

The status was right every time. The enum values (COMPLETED, TERMINATED, RECRUITING) explain themselves. Every failure came from the disease wording. Without the "e.g. Alzheimer Disease" hint, Claude searched for "Alzheimer's disease" and "NSCLC", and ClinicalTrials.gov returns different counts for those.

Two more lessons:

- **"AD" is ambiguous.** Both versions checked Alzheimer's and atopic dermatitis. That's a reasonable hedge, not a bug.
- **My scorer was too loose.** It only checked the status, so it said PASS while the real error was in the condition. A scorer that misses the cause will mislead you.

Was "Alzheimer's disease" wrong? Not really. It's a different search. The eval measures agreement with the wording I chose. So the fix belongs in the tool's code, not its description: normalize the condition to one trusted term before calling the API. A description is a hint the model may ignore. Code is a guarantee. With a small alias map, the no-description version went back to 8/8.

## What I'd tell myself at the start

- The model requests, your code executes. Everything else follows from that.
- Frameworks are worth it once you can say what each piece replaces.
- One run that looks the same proves nothing. Write down the questions and the correct answers first.
- Put the guarantees in code and the hints in the prompt.

## Next

Week 2: tools and MCP from the protocol up, starting with my own ClinicalTrials.gov server and a real medical vocabulary (MeSH) lookup to replace the hand-written alias map.

*Counts are from ClinicalTrials.gov as of December 11, 2026, and will change as the registry updates.*
