from langchain_core.tools import tool

from tools import openf1
from tools.race_analysis import clean_laps, is_list, stint_pace


@tool
def get_lap_times(driver_number: int, session_key: int) -> dict:
    """
    Returns a driver's lap times: pace summary per tyre stint (average, best,
    degradation in s/lap), the fastest lap, and every lap time in seconds.

    Use this tool when the user asks about:
    - lap times
    - race pace
    - fastest laps
    - consistency
    - performance over the course of a session.
    """
    laps = openf1.get("laps", session_key=session_key, driver_number=driver_number)
    if not is_list(laps):
        return {"error": laps.get("detail", "Unknown error")}
    if not laps:
        return {"error": f"No lap data found for driver {driver_number}."}

    stints = openf1.get("stints", session_key=session_key, driver_number=driver_number)
    pits = openf1.get("pit", session_key=session_key, driver_number=driver_number)
    pit_laps = {p.get("lap_number") for p in pits} if is_list(pits) else set()

    timed = [l for l in laps if l.get("lap_duration")]
    fastest = min(timed, key=lambda l: l["lap_duration"]) if timed else None
    clean = clean_laps(laps, pit_laps)

    return {
        "driver_number": driver_number,
        "session_key": session_key,
        "fastest_lap": {"lap": fastest["lap_number"], "time_s": round(fastest["lap_duration"], 3)} if fastest else None,
        "clean_laps": len(clean),
        "stint_pace": stint_pace(stints, laps, pit_laps) if is_list(stints) else [],
        # lap_number -> seconds; None = no time recorded (e.g. red flag / lap 1 timing gap)
        "lap_times_s": {
            l["lap_number"]: round(l["lap_duration"], 2) if l.get("lap_duration") else None
            for l in sorted(laps, key=lambda l: l["lap_number"])
        },
        "pit_laps": sorted(pit_laps - {None}),
        "notes": "Pace excludes lap 1, pit in/out laps and laps slower than 107% of the median.",
    }
