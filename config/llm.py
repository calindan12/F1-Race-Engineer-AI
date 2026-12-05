import os

import groq
from dotenv import load_dotenv
from langchain_groq import ChatGroq

load_dotenv()

MAIN_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
FAST_MODEL = os.getenv("GROQ_FAST_MODEL", "openai/gpt-oss-20b")

# Main model: strategy analysis and final report.
# max_retries=0 so a rate limit (429) fails fast and the fallback below takes over,
# instead of the client sleeping on the retry-after header.
_main = ChatGroq(
    model=MAIN_MODEL,
    temperature=0,
    reasoning_effort="medium",
    max_retries=0,
    request_timeout=90,
)

# Same job on the fast model, used when the main model hits its per-minute or daily limit
# (each Groq model has its own separate quota).
_main_fallback = ChatGroq(
    model=FAST_MODEL,
    temperature=0,
    reasoning_effort="medium",
    max_retries=4,
    request_timeout=90,
)

llm = (
    _main.with_fallbacks([_main_fallback], exceptions_to_handle=(groq.RateLimitError,))
    if FAST_MODEL != MAIN_MODEL
    else _main_fallback
)

# Fast model: simple classification/extraction steps (router, session lookup, tool selection).
llm_fast = ChatGroq(
    model=FAST_MODEL,
    temperature=0,
    reasoning_effort="low",
    max_retries=4,
    request_timeout=60,
)
