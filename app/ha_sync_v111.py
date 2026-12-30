from runtime import SITE
import json
import httpx
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from settings import load_settings

from runtime import BASE
CACHE = BASE / "data/private/ha_cache.json"
TZ = ZoneInfo(SITE["timezone"])

CACHE = BASE / "data/private/ha_cache.json"
def atomic_save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)

def weather_icon(condition):
    if condition in ("sunny", "clear-night"):
        return "sun"
    if condition in (
        "rainy", "pouring", "lightning-rainy",
        "hail", "snowy-rainy"
    ):
        return "rain"
    return "cloud"

def weather_label(condition):
    return {
        "partlycloudy": "Partly cloudy",
        "clear-night": "Clear",
        "windy-variant": "Windy",
        "lightning-rainy": "Thunderstorms",
        "exceptional": "Unusual conditions"
    }.get(condition, condition.capitalize())

def forecast_date(entry):
    return datetime.fromisoformat(
        entry["datetime"].replace("Z", "+00:00")
    ).astimezone(TZ).date()

def sync(only=None):
    config = load_settings()
    now = datetime.now(TZ)
    today = now.date()

    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    errors = dict(cache.get("errors", {})) if only else {}
    if only == "weather":
        errors.pop("weather", None)
    if only == "shopping":
        errors = {k:v for k,v in errors.items() if not k.startswith("todo.")}

    if not config.get("ha_url") or not config.get("ha_token"):
        atomic_save(CACHE, {"errors": {}, "last_attempt": now.isoformat()})
        print("Home Assistant not configured; using local dashboard data.")
        return

    headers = {
        "Authorization": f"Bearer {config['ha_token']}",
        "Content-Type": "application/json"
    }

    url = config["ha_url"].rstrip("/")

    with httpx.Client(
        headers=headers,
        timeout=20,
        follow_redirects=False,
        trust_env=False
    ) as client:

        def get_state(entity):
            r = client.get(f"{url}/api/states/{entity}")
            r.raise_for_status()
            return r.json()

        def service(domain, action, entity, **kwargs):
            r = client.post(
                f"{url}/api/services/{domain}/{action}"
                "?return_response",
                json={"entity_id": entity, **kwargs}
            )
            r.raise_for_status()
            return r.json()["service_response"][entity]

        entity = config.get("weather_entity")

        if entity and only != "shopping":
            try:
                state = get_state(entity)
                attrs = state["attributes"]

                observation = state.get("state")
                unknown = observation in (None, "unknown", "unavailable")
                if unknown:
                    print("Observation missing; requesting forecast independently.")
                unit = attrs.get("temperature_unit", "°F")

                def temp(value):
                    if value is None:
                        return "—"
                    if unit == "°C":
                        value = value * 9 / 5 + 32
                    return round(value)

                # HA feature flags: daily=1, hourly=2,
                # twice-daily=4.
                features = attrs.get("supported_features", 0)
                periods = []
                forecast_type = None

                for kind, flag in [
                    ("daily", 1),
                    ("twice_daily", 4),
                    ("hourly", 2)
                ]:
                    if not features & flag and not (unknown and not features and flag in (4,2)):
                        continue
                    try:
                        periods = service(
                            "weather", "get_forecasts",
                            entity, type=kind
                        )["forecast"]
                        # Reject stale or unusable responses before trying the next feed.
                        periods = [x for x in (periods or []) if isinstance(x, dict) and x.get("datetime")]
                        if any(forecast_date(x) == today + timedelta(days=1)
                               and isinstance(x.get("temperature"), (int,float)) for x in periods):
                            forecast_type = kind
                            break
                        periods = []
                        print("Forecast", kind, "missing tomorrow")
                    except (httpx.HTTPError, KeyError, TypeError, ValueError, AttributeError) as exc:
                        periods = []
                        print("Forecast",kind,type(exc).__name__,getattr(getattr(exc,"response",None),"status_code",""))
                        continue

                if not periods:
                    raise RuntimeError("Forecast unavailable")

                days = {}

                for entry in periods:
                    date = forecast_date(entry)
                    day = days.setdefault(date, {
                        "high": None,
                        "low": None,
                        "condition": None,
                        "rain": None
                    })

                    # Retain the day and night descriptions from the same HA feed.
                    if forecast_type in ("daily", "twice_daily"):
                        label = entry.get("condition")
                        if label:
                            key = "night_label" if entry.get("is_daytime") is False else "day_label"
                            day[key] = weather_label(label)
                        if entry.get("is_daytime") is not False:
                            day["wind"] = entry.get("wind_speed")
                            day["wind_unit"] = attrs.get("wind_speed_unit")

                    value = entry.get("temperature")
                    rain = entry.get(
                        "precipitation_probability"
                    )

                    if rain is not None:
                        day["rain"] = max(
                            day["rain"] or 0, rain
                        )

                    if forecast_type == "daily":
                        day["high"] = value
                        day["low"] = entry.get("templow")
                        day["condition"] = entry.get("condition")

                    elif forecast_type == "twice_daily":
                        if entry.get("is_daytime"):
                            day["high"] = value
                            day["condition"] = entry.get(
                                "condition"
                            )
                        else:
                            day["low"] = value
                            if not day["condition"]:
                                day["condition"] = entry.get(
                                    "condition"
                                )

                    elif value is not None:
                        day["high"] = max(
                            value,
                            day["high"]
                            if day["high"] is not None else value
                        )
                        day["low"] = min(
                            value,
                            day["low"]
                            if day["low"] is not None else value
                        )
                        if not day["condition"]:
                            day["condition"] = entry.get(
                                "condition"
                            )

                current = days.get(today, {})
                forecast = []

                for offset in range(1, 8):
                    date = today + timedelta(days=offset)
                    day = days.get(date, {})

                    if not day:
                        continue
                    forecast.append({
                        "day": date.strftime("%a"),
                        "condition": day.get("day_label") or (weather_label(day["condition"]) if day["condition"] else None),
                        "night_label": day.get("night_label"),
                        "wind": day.get("wind"),
                        "wind_unit": day.get("wind_unit"),
                        "date": date.isoformat(),
                        "icon": weather_icon(
                            day.get("condition") or ""
                        ),
                        "high": temp(day.get("high")),
                        "low": temp(day.get("low")),
                        "rain": day.get("rain")
                    })

                condition = (current.get("condition") or "unknown") if unknown else observation
                cache["weather"] = {
                    "temperature": temp(attrs.get("temperature")),
                    "condition": weather_label(condition),
                    "icon": weather_icon(condition),
                    "high": temp(current.get("high")),
                    "low": temp(current.get("low")),
                    "humidity": attrs.get("humidity"),
                    "wind_speed": attrs.get("wind_speed"),
                    "wind_speed_unit": attrs.get("wind_speed_unit"),
                    "rain": current.get("rain"),
                    "forecast_type": forecast_type,
                    "forecast": forecast
                }

                cache["weather_updated"] = now.isoformat()
                attribution = str(attrs.get("attribution",""))
                if "National Weather Service" in attribution or "NWS" in attribution:
                    from hourly_outlook import collect
                    collect(cache,now,client,url,entity,attrs,periods if forecast_type=="hourly" else None)

                print(
                    "Weather synced:",
                    cache["weather"]["temperature"],
                    "F;",
                    forecast_type,
                    "forecast"
                )

            except Exception as exc:
                errors["weather"] = type(exc).__name__
                from weather_freshness import age_text
                print(f"WEATHER SYNC FAILED ({type(exc).__name__}); showing {age_text(cache, now)}.", flush=True)
                weather = cache.get("weather", {})
                rows = weather.get("forecast", [])
                if cache.get("weather_updated","")[:10] != today.isoformat():
                    # Never present yesterday's high/low as today's. Keep original success time.
                    match = next((r for r in rows if r.get("date")==today.isoformat()),None)
                    if weather and weather.get("rolled_date") != today.isoformat():
                        weather.update(high="—",low="—",condition="Unknown",icon="cloud",rain=None,
                                       temperature="—",wind_speed=None,humidity=None,rolled_date=today.isoformat())
                        if match:
                            weather.update({k:match[k] for k in ("high","low","condition","icon","rain") if k in match})
                        weather["forecast"] = [r for r in rows if r.get("date","")>today.isoformat()]

        # Preserve completed items and group by store.
        selected = config.get("grocery_entities", [])
        grocery_cache = cache.get("grocery_lists", {})

        for entity in ([] if only=="weather" else selected):
            try:
                state = get_state(entity)
                name = state.get("attributes", {}).get(
                    "friendly_name", entity
                )

                result = service(
                    "todo", "get_items", entity,
                    status=["needs_action", "completed"]
                )

                items = [
                    {
                        "name": item["summary"],
                        "done": item.get("status") == "completed"
                    }
                    for item in result["items"]
                ]

                items.sort(key=lambda item: item["done"])

                grocery_cache[entity] = {
                    "name": name,
                    "items": items,
                    "updated": now.isoformat()
                }

                print(f"Grocery list synced: {name}, {len(items)} items")

            except Exception as exc:
                errors[entity] = type(exc).__name__
                print(f"Grocery sync failed: {entity}; retaining cache.")

        cache["grocery_lists"] = {
            entity: grocery_cache[entity]
            for entity in selected
            if entity in grocery_cache
        }

        cache["groceries"] = {
            entry["name"]: entry["items"]
            for entry in cache["grocery_lists"].values()
        }

    if only != "shopping":
        cache["weather_attempt"] = now.isoformat()
    if only != "weather":
        cache["shopping_attempt"] = now.isoformat()
    cache["last_attempt"] = now.isoformat()
    cache["errors"] = errors

    if not errors:
        cache["last_success"] = now.isoformat()

    atomic_save(CACHE, cache)

    print("Synchronization complete.")
    return cache

if __name__ == "__main__":
    sync()
