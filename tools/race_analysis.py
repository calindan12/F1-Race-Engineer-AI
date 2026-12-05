"""Pure helpers that turn raw OpenF1 rows into compact, pre-computed facts.

Everything here is deterministic Python so the LLM receives numbers it can quote
instead of raw timestamps it has to correlate itself.
"""

from bisect import bisect_right
from datetime import datetime
from statistics import mean, median

# Race control messages that are noise for analysis.
_NOISE = ("TRACK LIMITS", "TIME DELETED", "CLEAR IN TRACK SECTOR", "DRS ENABLED", "DRS DISABLED",
          "BLUE FLAG", "PIT EXIT OPEN", "PIT EXIT CLOSED", "GREEN LIGHT", "NOTED")
# Race control messages that always matter.
_IMPORTANT = ("SAFETY CAR", "VIRTUAL SAFETY CAR", "VSC", "RED FLAG", "PENALTY", "INVESTIGATION",
              "CHEQUERED", "RAIN", "SLIPPERY", "INCIDENT", "SESSION STARTED", "SUSPENDED", "RESUME")


def ts(value: str) -> float:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def is_list(data) -> bool:
    return isinstance(data, list)


class LapClock:
    """Maps a timestamp to the lap a reference driver was on (0 = before the start)."""

    def __init__(self, laps: list):
        rows = sorted((ts(l["date_start"]), l["lap_number"]) for l in laps if l.get("date_start"))
        self.starts = [r[0] for r in rows]
        self.numbers = [r[1] for r in rows]

    def lap_at(self, when) -> int:
        """when: ISO string or unix timestamp."""
        if not self.starts:
            return 0
        i = bisect_right(self.starts, when if isinstance(when, (int, float)) else ts(when))
        return self.numbers[i - 1] if i else 0


def position_timeline(positions: list) -> list:
    """Sorted (timestamp, position) for one driver, consecutive duplicates removed."""
    rows = sorted(((ts(p["date"]), p["position"]) for p in positions), key=lambda r: r[0])
    out = []
    for t, pos in rows:
        if not out or out[-1][1] != pos:
            out.append((t, pos))
    return out


def position_changes(driver_number: int, all_positions: list, clock: LapClock, acronyms: dict) -> dict:
    """Start/finish position and every change, each with lap number and the rival involved."""
    by_driver: dict = {}
    for p in all_positions:
        by_driver.setdefault(p["driver_number"], []).append(p)
    timelines = {d: position_timeline(rows) for d, rows in by_driver.items()}
    mine = timelines.get(driver_number, [])
    if not mine:
        return {"error": "No position data."}

    changes = []
    for (t_prev, p_prev), (t, p) in zip(mine, mine[1:]):
        # Rival: someone who moved from p to p_prev (or vice versa) within a few seconds.
        rival = None
        for d, tl in timelines.items():
            if d == driver_number:
                continue
            for (rt_prev, rp_prev), (rt, rp) in zip(tl, tl[1:]):
                if abs(rt - t) <= 5 and rp_prev == p and rp == p_prev:
                    rival = acronyms.get(d, str(d))
                    break
            if rival:
                break
        lap = clock.lap_at(t)
        change = {
            "lap": lap,
            "from": f"P{p_prev}",
            "to": f"P{p}",
            "result": "lost" if p > p_prev else "gained",
        }
        if rival:
            change["passed_by" if p > p_prev else "overtook"] = rival
        changes.append(change)

    return {
        "start_position": f"P{mine[0][1]}",
        "final_position": f"P{mine[-1][1]}",
        "net_change": mine[0][1] - mine[-1][1],
        "changes": changes,
    }


def clean_laps(laps: list, pit_laps: set) -> list:
    """Laps usable for pace: no lap 1, no pit in/out laps, no outliers (>107% of median)."""
    usable = [
        l for l in laps
        if l.get("lap_duration") and l["lap_number"] != 1
        and not l.get("is_pit_out_lap") and l["lap_number"] not in pit_laps
    ]
    if not usable:
        return []
    med = median(l["lap_duration"] for l in usable)
    return [l for l in usable if l["lap_duration"] <= med * 1.07]


def _slope(points: list) -> float:
    """Least-squares slope of lap time vs lap number (s/lap): tyre degradation trend."""
    if len(points) < 3:
        return 0.0
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    mx, my = mean(xs), mean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0


def stint_pace(stints: list, laps: list, pit_laps: set) -> list:
    clean = clean_laps(laps, pit_laps)
    out = []
    for s in sorted(stints, key=lambda s: s.get("stint_number") or s.get("lap_start") or 0):
        start, end = s.get("lap_start"), s.get("lap_end")
        in_stint = [l for l in clean if start is not None and end is not None and start <= l["lap_number"] <= end]
        row = {
            "compound": s.get("compound"),
            "laps": f"{start}-{end}",
            "tyre_age_at_start": s.get("tyre_age_at_start"),
        }
        if in_stint:
            times = [l["lap_duration"] for l in in_stint]
            row.update({
                "clean_laps": len(times),
                "avg_lap_s": round(mean(times), 3),
                "best_lap_s": round(min(times), 3),
                "degradation_s_per_lap": round(_slope([(l["lap_number"], l["lap_duration"]) for l in in_stint]), 3),
            })
        out.append(row)
    return out


def stints_short(stints: list) -> str:
    """'SOFT 1-12, MEDIUM 13-28, ...' for compact rival summaries."""
    rows = sorted(stints, key=lambda s: s.get("stint_number") or 0)
    return ", ".join(f"{(s.get('compound') or '?')[:1]} {s.get('lap_start')}-{s.get('lap_end')}" for s in rows)


def relevant_race_control(messages: list, driver_number=None, limit: int = 25) -> list:
    out = []
    for m in messages:
        text = (m.get("message") or "").upper()
        mentions_driver = driver_number is not None and (
            m.get("driver_number") == driver_number or f"CAR {driver_number} " in text + " "
        )
        important = m.get("category") == "SafetyCar" or (m.get("flag") or "").upper() in ("RED", "CHEQUERED") \
            or any(k in text for k in _IMPORTANT)
        keep = (mentions_driver and "TRACK LIMITS" not in text) or (
            important and not any(k in text for k in _NOISE)
        )
        if not keep:
            continue
        out.append({"lap": m.get("lap_number"), "category": m.get("category"), "message": m.get("message")})
    return out[:limit]


def track_limits_summary(messages: list, acronyms: dict) -> dict:
    counts: dict = {}
    for m in messages:
        text = (m.get("message") or "").upper()
        if "TRACK LIMITS" in text and m.get("driver_number"):
            name = acronyms.get(m["driver_number"], str(m["driver_number"]))
            counts[name] = counts.get(name, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))
