from difflib import get_close_matches
from typing import Optional

from langchain_core.tools import tool

from tools import openf1

# Session used when no session_key is given (general "who is X" questions).
DEFAULT_SESSION_KEY = 11307


def find_driver(drivers: list, driver_name: str):
    """Match by full name, last name, acronym or broadcast name (case-insensitive)."""
    query = driver_name.strip().lower()
    for driver in drivers:
        full_name = f"{driver.get('first_name', '')} {driver.get('last_name', '')}".lower()
        candidates = (
            full_name,
            (driver.get("last_name") or "").lower(),
            (driver.get("name_acronym") or "").lower(),
            (driver.get("broadcast_name") or "").lower(),
        )
        if query in candidates or query in full_name or str(driver.get("driver_number")) == query:
            return driver

    # Tolerate typos ("Verstapen", "Leclrec"): closest full or last name, if close enough.
    names = {}
    for driver in drivers:
        full_name = f"{driver.get('first_name', '')} {driver.get('last_name', '')}".lower()
        names[full_name] = driver
        names[(driver.get("last_name") or "").lower()] = driver
    close = get_close_matches(query, [n for n in names if n], n=1, cutoff=0.8)
    return names[close[0]] if close else None


@tool
def get_driver_info(driver_name: str, session_key: Optional[int] = None) -> dict:
    """Returns driver information: full name, team, driver_number and acronym.

    driver_name can be the full name, the last name or the 3-letter acronym
    (e.g. "Charles Leclerc", "Leclerc", "LEC").
    Pass session_key when the question is about a specific session, so the
    driver's team and number match that season."""
    session = session_key or DEFAULT_SESSION_KEY
    drivers = openf1.get("drivers", session_key=session)
    if not isinstance(drivers, list):
        return {"error": drivers.get("detail", "Unknown error")}

    driver = find_driver(drivers, driver_name)
    if not driver:
        return {"error": f"Driver '{driver_name}' not found in session {session}"}

    return {
        "full_name": f"{driver['first_name']} {driver['last_name']}",
        "team_name": driver["team_name"],
        "driver_number": driver["driver_number"],
        "acronym": driver["name_acronym"],
    }
