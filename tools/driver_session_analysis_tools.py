from concurrent.futures import ThreadPoolExecutor

from langchain_core.tools import tool

from tools import openf1
from tools.driver_tools import find_driver
from tools.race_analysis import (
    LapClock,
    is_list,
    position_changes,
    position_timeline,
    relevant_race_control,
    stint_pace,
    stints_short,
    track_limits_summary,
    ts,
)

_SESSION_ENDPOINTS = {
    "drivers": "drivers",
    "results": "session_result",
    "positions": "position",
    "stints": "stints",
    "pits": "pit",
    "race_control": "race_control",
}


def _position_at(timeline: list, t: float):
    pos = None
    for when, p in timeline:
        if when > t:
            break
        pos = p
    return f"P{pos}" if pos else None


@tool
def get_driver_session_analysis(driver_name: str, session_key: int) -> dict:
    """ONE call that returns everything needed to explain a driver's session,
    already analysed and with lap numbers:
    - start/final position and every position change (lap, from/to, who passed whom)
    - pit stops (lap, pit lane time, position before/after)
    - tyre stints with pace per stint (average/best lap, degradation s/lap)
    - direct rivals (drivers involved in his position changes or finishing next to him)
      with their tyre strategy and pit laps
    - relevant race control events (safety cars, flags, penalties, incidents involving him)

    Prefer this tool for any question about how/why a driver performed in a session
    (positions lost/gained, strategy, pace). driver_name may be a full name, last name
    or acronym."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            name: pool.submit(openf1.get, endpoint, session_key=session_key)
            for name, endpoint in _SESSION_ENDPOINTS.items()
        }
        data = {name: f.result() for name, f in futures.items()}

    drivers = data["drivers"]
    if not is_list(drivers):
        return {"error": drivers.get("detail", "Could not load drivers")}
    driver = find_driver(drivers, driver_name)
    if not driver:
        return {"error": f"Driver '{driver_name}' not found in session {session_key}"}

    num = driver["driver_number"]
    acronyms = {d["driver_number"]: d["name_acronym"] for d in drivers}
    teams = {d["driver_number"]: d.get("team_name") for d in drivers}

    laps = openf1.get("laps", session_key=session_key, driver_number=num)
    laps = laps if is_list(laps) else []
    clock = LapClock(laps)

    def rows(name):
        value = data[name]
        return value if is_list(value) else []

    my_pits = [p for p in rows("pits") if p.get("driver_number") == num]
    my_stints = [s for s in rows("stints") if s.get("driver_number") == num]
    my_positions = [p for p in rows("positions") if p.get("driver_number") == num]
    timeline = position_timeline(my_positions)

    result_row = next((r for r in rows("results") if r.get("driver_number") == num), {})
    positions = position_changes(num, rows("positions"), clock, acronyms) if rows("positions") else {
        "error": "No position data."}

    pit_stops = []
    for p in sorted(my_pits, key=lambda p: p.get("lap_number") or 0):
        stop = {"lap": p.get("lap_number"), "pit_lane_s": p.get("pit_duration") or p.get("lane_duration")}
        if p.get("date") and timeline:
            t = ts(p["date"])
            stop["position_before"] = _position_at(timeline, t - 2)
            stop["position_after"] = _position_at(timeline, t + 90)
        pit_stops.append(stop)

    # Rivals: drivers involved in his position changes + drivers finishing within 2 places.
    rival_names = {c.get("passed_by") or c.get("overtook") for c in positions.get("changes", [])} - {None}
    finish = result_row.get("position")
    rival_numbers = {n for n, a in acronyms.items() if a in rival_names}
    if finish:
        rival_numbers |= {
            r["driver_number"] for r in rows("results")
            if r.get("position") and abs(r["position"] - finish) <= 2 and r["driver_number"] != num
        }
    results_by_driver = {r["driver_number"]: r for r in rows("results")}
    rivals = []
    for n in sorted(rival_numbers, key=lambda n: results_by_driver.get(n, {}).get("position") or 99):
        r = results_by_driver.get(n, {})
        rivals.append({
            "driver": acronyms.get(n, str(n)),
            "team": teams.get(n),
            "final_position": f"P{r['position']}" if r.get("position") else ("DNF" if r.get("dnf") else None),
            "tyres": stints_short([s for s in rows("stints") if s.get("driver_number") == n]),
            "pit_laps": sorted(p.get("lap_number") for p in rows("pits") if p.get("driver_number") == n),
        })

    track_limits = track_limits_summary(rows("race_control"), acronyms)

    return {
        "driver": {
            "name": f"{driver['first_name']} {driver['last_name']}",
            "acronym": driver["name_acronym"],
            "number": num,
            "team": driver.get("team_name"),
        },
        "session_key": session_key,
        "result": {
            "final_position": result_row.get("position"),
            "gap_to_leader": result_row.get("gap_to_leader"),
            "laps": result_row.get("number_of_laps"),
            "points": result_row.get("points"),
            "dnf": result_row.get("dnf"),
            "dsq": result_row.get("dsq"),
        },
        "positions": positions,
        "pit_stops": pit_stops,
        "stints": stint_pace(my_stints, laps, {p.get("lap_number") for p in my_pits}),
        "rivals": rivals,
        "race_control": relevant_race_control(rows("race_control"), num),
        "track_limits_warnings": track_limits.get(driver["name_acronym"], 0),
        "notes": "Lap numbers are this driver's own lap count. Lap 0 = before the start (grid). "
                 "Pace excludes lap 1, pit in/out laps and laps slower than 107% of the median.",
    }
