from agents.race_engineer import race_engineer_agent


def race_engineer_node(state):

    report = race_engineer_agent.invoke({
        "question": state["question"],
        "strategy_analysis": state.get("strategy_analysis") or "(not needed for this question)",
        "driver_data": state["tool_result"],
    })

    return {
        "report": report
    }
