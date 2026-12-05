import json
import time

from langchain_core.messages import ToolMessage
# Thread pool that copies the LangGraph/LangChain context into each worker thread.
from langchain_core.runnables.config import ContextThreadPoolExecutor
from langgraph.config import get_stream_writer

from agents.data_analyst import data_agent, execute_tool

# Rounds of "LLM picks tools -> tools run". With get_driver_session_analysis most
# questions need 1 data round + 1 round where the model confirms it is done.
MAX_ROUNDS = 4

SELF_CONTAINED_TOOLS = {"get_driver_session_analysis", "get_weather"}

# Per-tool output budget (characters) so the combined data fits the LLM context.
MAX_TOOL_CHARS = 8000


def _compact(tool_name, result):
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except ValueError:
            pass

    if isinstance(result, list) and len(result) > 20:
        result = result[:15]

    text = json.dumps(result, ensure_ascii=False, default=str) if isinstance(result, (dict, list)) else str(result)
    if len(text) > MAX_TOOL_CHARS:
        text = text[:MAX_TOOL_CHARS] + " ...[TRUNCATED]"
    return text


def _writer():
    # Emits progress events to graph.stream(..., stream_mode="custom") consumers
    # (the web UI). Outside of streaming there is no writer, so it becomes a no-op.
    try:
        return get_stream_writer()
    except Exception:
        return lambda _event: None


def data_analyst_node(state):
    print("state data_analyst_node:", state)
    emit = _writer()

    agent_input = {
        "question": state["question"],
        "session_key": state.get("session_key", ""),
    }

    messages = []
    collected = []  # (tool_name, args, compact_text)
    seen = set()

    for round_no in range(1, MAX_ROUNDS + 1):
        response = data_agent.invoke({**agent_input, "messages": messages})
        print(f"[runda {round_no}] Tool calls detectate:", response.tool_calls)

        if not response.tool_calls:
            break

        messages.append(response)

        # Run this round's new tool calls in parallel.
        new_calls = []
        for tool_call in response.tool_calls:
            key = (tool_call["name"], json.dumps(tool_call["args"], sort_keys=True))
            if key not in seen:
                seen.add(key)
                new_calls.append(tool_call)

        def run(tool_call):
            print(f"Se execută unealta: {tool_call['name']} {tool_call['args']}")
            emit({"type": "tool_start", "round": round_no, "tool": tool_call["name"], "args": tool_call["args"]})
            started = time.perf_counter()
            try:
                result = execute_tool(tool_call)
            except Exception as e:
                result = {"error": str(e)}
            text = _compact(tool_call["name"], result)
            emit({
                "type": "tool_end",
                "round": round_no,
                "tool": tool_call["name"],
                "args": tool_call["args"],
                "ok": not (isinstance(result, dict) and "error" in result),
                "seconds": round(time.perf_counter() - started, 2),
                "chars": len(text),
            })
            return text

        with ContextThreadPoolExecutor(max_workers=4) as pool:
            texts = dict(zip((c["id"] for c in new_calls), pool.map(run, new_calls)))

        for tool_call in response.tool_calls:
            text = texts.get(tool_call["id"], "Already called with these arguments; see the earlier result.")
            if tool_call["id"] in texts:
                collected.append((tool_call["name"], tool_call["args"], text))
            messages.append(ToolMessage(content=text, tool_call_id=tool_call["id"]))

        # A round that fetched a full driver analysis (optionally with weather) and succeeded has
        # complete data: skip the extra LLM round that would just confirm it is done.
        names = {c["name"] for c in response.tool_calls}
        if "get_driver_session_analysis" in names and names <= SELF_CONTAINED_TOOLS \
                and not any('"error"' in texts.get(c["id"], "")[:40] for c in response.tool_calls):
            print("Date complete; se omite runda de confirmare.")
            break

    if not collected:
        return {"tool_result": "Nu s-au putut colecta date din unelte."}

    formatted_tool_result = ""
    for tool_name, args, text in collected:
        formatted_tool_result += f"\n--- DATE DIN UNEALTA: {tool_name} {json.dumps(args)} ---\n{text}\n"

    print(f"Unelte apelate: {[c[0] for c in collected]} ({len(formatted_tool_result)} caractere)")

    return {"tool_result": formatted_tool_result}
