from datetime import datetime, timezone
from typing import Optional

from langchain_core.tools import tool

from tools import openf1
from tools.driver_tools import find_driver
from tools.race_analysis import is_list, ts


def _latest_standings_session(year: int):
    """Most recent finished Race/Sprint of the season that has championship data."""
    sessions = []
    for name in ("Race", "Sprint"):
        rows = openf1.get("sessions", year=year, session_name=name)
        if is_list(rows):
            sessions += rows
    now = datetime.now(timezone.utc).timestamp()
    finished = sorted(
        (s for s in sessions if s.get("date_end") and ts(s["date_end"]) < now and not s.get("is_cancelled")),
        key=lambda s: s["date_end"],
        reverse=True,
    )
    for session in finished[:4]:
        drivers = openf1.get("championship_drivers", session_key=session["session_key"])
        if is_list(drivers) and drivers:
            teams = openf1.get("championship_teams", session_key=session["session_key"])
            return session, drivers, teams if is_list(teams) else []
    return None, [], []


@tool
def get_driver_standings(year: Optional[int] = None, driver_name: Optional[str] = None) -> dict:
    """Returns the official Formula 1 championship standings (drivers and constructors):
    position and points of every driver and team, as of the latest finished race or sprint
    of the season, plus the change from the previous round.

    - year: season (default: current season; falls back to the previous one if the
      current season has no data yet).
    - driver_name: optional; when given, that driver's row is returned separately as 'driver'.

    Use this tool for questions like "who leads the championship", "what position is X in
    the standings", "how many points does X have", "constructors' standings"."""
    years = [year] if year else [datetime.now(timezone.utc).year, datetime.now(timezone.utc).year - 1]
    session, drivers, teams = None, [], []
    for y in years:
        session, drivers, teams = _latest_standings_session(y)
        if session:
            break
    if not session:
        return {"error": f"No championship standings available for {years[0]}."}

    roster = openf1.get("drivers", session_key=session["session_key"])
    roster = roster if is_list(roster) else []
    by_number = {d["driver_number"]: d for d in roster}

    def fmt_points(value):
        return int(value) if value is not None and float(value).is_integer() else value

    driver_rows = []
    for row in sorted(drivers, key=lambda r: r.get("position_current") or 99):
        info = by_number.get(row["driver_number"], {})
        driver_rows.append({
            "position": row.get("position_current"),
            "driver": f"{info.get('first_name', '')} {info.get('last_name', '')}".strip() or str(row["driver_number"]),
            "acronym": info.get("name_acronym"),
            "number": row["driver_number"],
            "team": info.get("team_name"),
            "points": fmt_points(row.get("points_current")),
            "points_gained_last_round": fmt_points((row.get("points_current") or 0) - (row.get("points_start") or 0)),
            "position_change_last_round": (row.get("position_start") or 0) - (row.get("position_current") or 0),
        })

    team_rows = [
        {"position": t.get("position_current"), "team": t.get("team_name"), "points": fmt_points(t.get("points_current"))}
        for t in sorted(teams, key=lambda t: t.get("position_current") or 99)
    ]

    def line(r):
        delta = r["position_change_last_round"]
        move = f", {'+' if delta > 0 else ''}{delta} places" if delta else ""
        return (f"P{r['position']} {r['acronym']} {r['driver']} ({r['team']}) - {r['points']} pts "
                f"(+{r['points_gained_last_round']} last round{move})")

    result = {
        "season": session.get("year"),
        "after": f"{session.get('country_name')} {session.get('session_name')} ({session['date_start'][:10]})",
        # One line per driver/team keeps the payload small for the LLM.
        "drivers": [line(r) for r in driver_rows],
        "constructors": [f"P{t['position']} {t['team']} - {t['points']} pts" for t in team_rows],
    }

    if driver_name:
        match = find_driver(roster, driver_name)
        row = next((r for r in driver_rows if match and r["number"] == match["driver_number"]), None)
        if row and driver_rows:
            row = {**row, "gap_to_leader": fmt_points(driver_rows[0]["points"] - row["points"])}
        result["driver"] = row or {"error": f"Driver '{driver_name}' not found in the standings."}

    return result
