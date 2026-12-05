def analysis_router(state):

    question = state["question"].lower()

    # Word stems, so inflected forms match too ("strategia", "influențat", "comparați").
    analysis_words = [
        "analiz", "evolu", "compar", "de ce", "strategi", "performan", "ritm", "pace",
        "avantaj", "dezavantaj", "influen", "impact", "pierdut", "câștigat", "castigat",
        "why", "how did", "strategy", "tyre", "anvelop", "pneu",
    ]

    if any(word in question for word in analysis_words):
        return "strategy"

    return "report"
