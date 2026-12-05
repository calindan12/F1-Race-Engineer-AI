from langchain_core.tools import tool

from tools import openf1
from tools.race_analysis import LapClock, is_list, position_changes


@tool
def get_position_history(driver_number: int, session_key: int) -> dict:
    """
    Returns a driver's start and final position and every position change during
    a session, each with the lap number and the rival who passed / was passed.

    Use this tool when the user asks how a driver's position evolved,
    when they gained or lost positions, or about overtakes during a session.
    """
    positions = openf1.get("position", session_key=session_key)
    if not is_list(positions):
        return {"error": positions.get("detail", "Unknown error")}
    if not any(p.get("driver_number") == driver_number for p in positions):
        return {"error": "No position history found."}

    laps = openf1.get("laps", session_key=session_key, driver_number=driver_number)
    drivers = openf1.get("drivers", session_key=session_key)
    acronyms = {d["driver_number"]: d["name_acronym"] for d in drivers} if is_list(drivers) else {}

    return {
        "driver_number": driver_number,
        "session_key": session_key,
        **position_changes(driver_number, positions, LapClock(laps if is_list(laps) else []), acronyms),
    }
