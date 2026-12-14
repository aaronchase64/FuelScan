import requests


def submit(cfg, fields):
    def amount(key):
        return fields[key].replace(".", cfg["decimal"])

    response = requests.post(
        cfg["url"].rstrip("/") + "/api/vehicle/gasrecords/add",
        params={"vehicleId": fields["vehicle"]},
        headers={"x-api-key": cfg["api_key"]},
        data={"Date": fields["date"], "Odometer": fields["km"],
              "FuelConsumed": amount("liters"), "Cost": amount("price"),
              "IsFillToFull": fields["full"], "MissedFuelUp": "false",
              "Tags": fields.get("station", ""),
              "Notes": "FuelScan " + fields["fuel"]},
        timeout=(4, 15), allow_redirects=False)
    if response.status_code != 200:
        return f"HTTP {response.status_code}. Bitte vor erneutem Senden in LubeLogger prüfen."
    result = response.json()
    if result.get("success", result.get("Success")) is not True:
        return "Keine Bestätigung. Bitte Fahrzeug-ID, Rechte und Zahlenformat prüfen."
    return ""
