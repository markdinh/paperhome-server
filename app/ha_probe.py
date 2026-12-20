import json
import httpx
from settings import load_settings

config = load_settings()

url = config["ha_url"].rstrip("/")
weather = config.get("weather_entity")
groceries = config.get("grocery_entities", [])

headers = {
    "Authorization": f"Bearer {config['ha_token']}",
    "Content-Type": "application/json"
}

with httpx.Client(
    headers=headers,
    timeout=20,
    follow_redirects=False,
    trust_env=False
) as client:

    if weather:
        print("\n=== CURRENT WEATHER ===")

        response = client.get(
            f"{url}/api/states/{weather}"
        )
        response.raise_for_status()

        print(json.dumps(response.json(), indent=2))

        for forecast_type in ["daily", "twice_daily", "hourly"]:
            print(f"\n=== {forecast_type.upper()} FORECAST ===")

            response = client.post(
                f"{url}/api/services/weather/get_forecasts?return_response",
                json={
                    "entity_id": weather,
                    "type": forecast_type
                }
            )

            print("HTTP status:", response.status_code)

            if response.is_success:
                result = response.json()
                forecast = (
                    result.get("service_response", {})
                    .get(weather, {})
                    .get("forecast", [])
                )

                print("Forecast entries:", len(forecast))
                print(json.dumps(forecast[:6], indent=2))
            else:
                print("Forecast type unavailable")

    for entity in groceries:
        print(f"\n=== GROCERY LIST: {entity} ===")

        response = client.post(
            f"{url}/api/services/todo/get_items?return_response",
            json={
                "entity_id": entity,
                "status": ["needs_action", "completed"]
            }
        )

        print("HTTP status:", response.status_code)

        if response.is_success:
            result = response.json()
            items = (
                result.get("service_response", {})
                .get(entity, {})
                .get("items", [])
            )

            print("Total items:", len(items))
            print(json.dumps(items[:5], indent=2))
        else:
            print("Unable to retrieve grocery items")

print("\nProbe complete.")
