from typing import Optional

from langchain_core.tools import tool

from tools import openf1
from tools.race_analysis import is_list, relevant_race_control, track_limits_summary


@tool
def get_race_control(session_key: int, driver_number: Optional[int] = None) -> dict:
    """
    Returns the relevant Race Control events of a session, each with its lap number:
    safety cars, VSC, red flags, penalties, investigations, incidents, rain/slippery
    track warnings. Routine noise (DRS toggles, sector clears, individual track-limit
    deletions) is filtered out; track-limit warnings are summarised as counts per driver.

    Pass driver_number to also include every message about that driver.
    Use this tool when the user asks about Safety Cars, Virtual Safety Cars,
    Red Flags, penalties or race incidents.
    """
    messages = openf1.get("race_control", session_key=session_key)
    if not is_list(messages):
        return {"error": messages.get("detail", "Unknown error")}
    if not messages:
        return {"error": "No race control messages found."}

    drivers = openf1.get("drivers", session_key=session_key)
    acronyms = {d["driver_number"]: d["name_acronym"] for d in drivers} if is_list(drivers) else {}

    return {
        "session_key": session_key,
        "events": relevant_race_control(messages, driver_number, limit=40),
        "track_limits_warnings_per_driver": track_limits_summary(messages, acronyms),
        "total_messages": len(messages),
    }
