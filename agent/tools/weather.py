"""Weather tool (Open-Meteo, no API key). Opens the dashboard and reads a short summary aloud."""
from datetime import datetime

import requests

import config
from ui.state import state
from .registry import ToolResult, tool

WMO = {
    0: ("Clear sky", "☀️"), 1: ("Mainly clear", "🌤️"), 2: ("Partly cloudy", "⛅"), 3: ("Overcast", "☁️"),
    45: ("Fog", "🌫️"), 48: ("Freezing fog", "🌫️"),
    51: ("Light drizzle", "🌦️"), 53: ("Drizzle", "🌦️"), 55: ("Heavy drizzle", "🌧️"),
    56: ("Freezing drizzle", "🌧️"), 57: ("Freezing drizzle", "🌧️"),
    61: ("Light rain", "🌧️"), 63: ("Rain", "🌧️"), 65: ("Heavy rain", "🌧️"),
    66: ("Freezing rain", "🌧️"), 67: ("Freezing rain", "🌧️"),
    71: ("Light snow", "🌨️"), 73: ("Snow", "🌨️"), 75: ("Heavy snow", "❄️"), 77: ("Snow grains", "🌨️"),
    80: ("Light showers", "🌦️"), 81: ("Showers", "🌧️"), 82: ("Violent showers", "⛈️"),
    85: ("Snow showers", "🌨️"), 86: ("Heavy snow showers", "❄️"),
    95: ("Thunderstorm", "⛈️"), 96: ("Thunderstorm with hail", "⛈️"), 99: ("Thunderstorm with hail", "⛈️"),
}


def _describe(code, is_day=1):
    desc, emoji = WMO.get(code, ("Unknown", "🌡️"))
    if not is_day and code in (0, 1):
        emoji = "🌙"
    return desc, emoji


def _locate(query: str):
    """Return (city, region, lat, lon) for a named place, or for the user's IP address."""
    query = (query or config.HOME_LOCATION or "").strip()
    if query:
        r = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                         params={"name": query, "count": 1, "language": "en"}, timeout=8).json().get("results")
        if not r:
            raise ValueError(f"Could not find a place called {query}")
        r = r[0]
        return r["name"], r.get("admin1") or r.get("country") or "", r["latitude"], r["longitude"]
    for url in ("https://ipwho.is/", "https://ipapi.co/json/"):
        try:
            j = requests.get(url, timeout=6).json()
            if j.get("latitude") is not None and j.get("longitude") is not None:
                return (j.get("city") or "your area",
                        j.get("region") or j.get("country_name") or j.get("country") or "",
                        j["latitude"], j["longitude"])
        except Exception:
            continue
    raise RuntimeError("Could not work out where you are")


def _hour_label(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%I %p").lstrip("0")


def build(j: dict, city: str, region: str) -> tuple[dict, str]:
    """Turn an Open-Meteo response into (dashboard data, spoken summary)."""
    metric = config.UNITS == "metric"
    cur, hr, dy = j["current"], j["hourly"], j["daily"]
    desc, emoji = _describe(cur["weather_code"], cur.get("is_day", 1))

    times = hr["time"]
    now_h = cur["time"][:13]
    start = next((i for i, t in enumerate(times) if t.startswith(now_h)), 0)
    hours = []
    for i in range(start + 1, min(start + 13, len(times))):
        hours.append({"label": _hour_label(times[i]), "temp": round(hr["temperature_2m"][i]),
                      "pop": int(hr["precipitation_probability"][i] or 0),
                      "emoji": _describe(hr["weather_code"][i])[1]})

    days = []
    for i, day in enumerate(dy["time"]):
        days.append({"label": "Today" if i == 0 else datetime.fromisoformat(day).strftime("%a"),
                     "hi": round(dy["temperature_2m_max"][i]), "lo": round(dy["temperature_2m_min"][i]),
                     "pop": int(dy["precipitation_probability_max"][i] or 0),
                     "emoji": _describe(dy["weather_code"][i])[1]})

    def clock(iso):
        return datetime.fromisoformat(iso).strftime("%I:%M %p").lstrip("0")

    uv = dy.get("uv_index_max", [None])[0]
    data = {
        "place": f"{city}, {region}" if region else city,
        "updated": datetime.now().strftime("%I:%M %p").lstrip("0"),
        "units": {"t": "°C" if metric else "°F", "w": "km/h" if metric else "mph"},
        "current": {"temp": round(cur["temperature_2m"]), "feels": round(cur["apparent_temperature"]),
                    "humidity": round(cur["relative_humidity_2m"]), "wind": round(cur["wind_speed_10m"]),
                    "pressure": round(cur["pressure_msl"]), "desc": desc, "emoji": emoji},
        "uv": "-" if uv is None else round(uv),
        "sunrise": clock(dy["sunrise"][0]), "sunset": clock(dy["sunset"][0]),
        "hourly": hours, "daily": days,
    }

    c, today = data["current"], days[0]
    summary = (f"Right now it's {c['temp']} degrees and {desc.lower()} in {city}, "
               f"feeling like {c['feels']}. Today's high is {today['hi']} and the low is {today['lo']}")
    summary += f", with a {today['pop']} percent chance of rain." if today["pop"] >= 20 else "."
    if today["pop"] >= 50:
        summary += " You may want an umbrella."
    return data, summary


@tool(
    "get_weather",
    "Get the current weather and forecast. Leave location empty for the user's own area.",
    {"type": "object",
     "properties": {"location": {"type": "string", "description": "City name, or empty for the user's own area"}},
     "required": []},
)
def get_weather(speaker, location: str = "") -> ToolResult:
    state.set_status("searching", "Fetching the weather...")
    city, region, lat, lon = _locate(location)
    metric = config.UNITS == "metric"
    j = requests.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 5,
        "temperature_unit": "celsius" if metric else "fahrenheit",
        "wind_speed_unit": "kmh" if metric else "mph",
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,"
                   "wind_speed_10m,pressure_msl,is_day",
        "hourly": "temperature_2m,precipitation_probability,weather_code",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
                 "sunrise,sunset,uv_index_max",
    }, timeout=10).json()
    data, summary = build(j, city, region)
    return ToolResult(text=f"Weather for {data['place']} is on the dashboard and was read aloud. {summary}",
                      speak=summary, display=("weather", data), final=True)
