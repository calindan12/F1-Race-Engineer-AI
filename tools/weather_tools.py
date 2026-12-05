from statistics import mean

from langchain_core.tools import tool

from tools import openf1
from tools.race_analysis import is_list, ts

# One timeline sample every N minutes.
SAMPLE_MINUTES = 10


@tool
def get_weather(session_key: int) -> dict:
    """
    Returns the weather of a Formula 1 session: min/avg/max track and air
    temperature, whether it rained, humidity and wind, plus a timeline sampled
    every 10 minutes.
    Use this tool when the user asks about weather, track conditions,
    temperature, rainfall, or how weather affected a race or qualifying session.
    """
    weather = openf1.get("weather", session_key=session_key)
    if not is_list(weather):
        return {"error": weather.get("detail", "Unknown error")}
    if not weather:
        return {"error": "No weather data found."}

    def stats(field):
        values = [w[field] for w in weather if w.get(field) is not None]
        if not values:
            return None
        return {"min": round(min(values), 1), "avg": round(mean(values), 1), "max": round(max(values), 1)}

    rows = sorted(weather, key=lambda w: w["date"])
    timeline, last = [], None
    for w in rows:
        t = ts(w["date"])
        if last is None or t - last >= SAMPLE_MINUTES * 60:
            timeline.append({
                "time_utc": w["date"][11:16],
                "track_c": w.get("track_temperature"),
                "air_c": w.get("air_temperature"),
                "rain": bool(w.get("rainfall")),
            })
            last = t

    return {
        "session_key": session_key,
        "track_temperature_c": stats("track_temperature"),
        "air_temperature_c": stats("air_temperature"),
        "humidity_pct": stats("humidity"),
        "wind_speed_ms": stats("wind_speed"),
        "rain_detected": any(w.get("rainfall") for w in weather),
        "timeline": timeline,
        "notes": "Times are UTC; weather is sampled for the whole session window.",
    }
