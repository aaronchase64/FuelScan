"""Fuel history for OCR suggestions and a fresh check before submitting."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import requests


def latest(api, vehicle):
    try:
        response = requests.get(
            api["url"].rstrip("/") + "/api/vehicle/gasrecords",
            params={"vehicleId": vehicle["id"]},
            headers={"x-api-key": api["api_key"], "culture-invariant": "true"},
            timeout=(3, 6), allow_redirects=False)
        if response.status_code != 200:
            return None
        rows = response.json()
        if not isinstance(rows, list) or not rows:
            return None
        values = [(date.fromisoformat(str(row["date"])[:10]), int(str(row["odometer"])))
                  for row in rows]
        day, km = max(values)
        if km <= 0 or day > date.today():
            return None
        return {"date": day.isoformat(), "km": km}
    except (requests.RequestException, ValueError, TypeError, KeyError):
        return None


def references(api, cars, ready):
    def lookup(item):
        key, car = item
        live = latest(api, car) if ready else None
        return key, dict(car, **(live or {}), live=bool(live))
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(pool.map(lookup, cars.items()))


def plausible(km, car, tolerance, limit):
    delta = int(km) - car["km"]
    return 0 < delta <= limit if car.get("live") else abs(delta) <= tolerance


def warning(fields, ref, limit):
    if not ref:
        return "Kein aktueller Tankstand aus LubeLogger verfügbar."
    km = int(fields["km"])
    delta = km - ref["km"]
    if fields["date"] < ref["date"] or not 0 < delta <= limit:
        return (f"Letzte Betankung am {ref['date']} bei {ref['km']} km. "
                f"Differenz {delta:+d} km. Bitte Datum und Kilometerstand prüfen.")
    return ""
