from agents.data_analyst import execute_tool
from agents.context_agent import context_agent


def context_node(state):
    print("state primit: ", state)
    response = context_agent.invoke({
        "question": state["question"],
    })
    print(response.tool_calls)

    if not response.tool_calls:
        return {"report": "Nu am putut identifica despre ce cursă sau sesiune este vorba. "
                          "Menționează țara, anul și, opțional, sesiunea (ex: „Belgia 2023, cursa”)."}

    args = response.tool_calls[0]["args"]
    result = execute_tool(response.tool_calls[0])
    print("rezultat: ", result)

    if not isinstance(result, dict) or "meeting_key" not in result:
        detail = result.get("error") if isinstance(result, dict) else result
        where = " ".join(str(args.get(k)) for k in ("session_name", "country_name", "year") if args.get(k))
        return {"report": f"Nu am găsit sesiunea căutată ({where}) în datele OpenF1. "
                          f"Detaliu: {str(detail).rstrip('.')}. Verifică țara și anul; OpenF1 are date începând cu 2023."}

    return {
        "meeting_key": result["meeting_key"],
        "session_key": result["session_key"],
        "country_name": result["country_name"],
        "session_name": result["session_name"],
        "year": result["year"]
    }
