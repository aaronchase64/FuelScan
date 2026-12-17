from io import BytesIO
from unittest.mock import patch
from PIL import Image, ImageDraw, ImageFont
import main
from ocr import parse, station_name, STATIONS
for brand in STATIONS:
    assert station_name(brand.lower() + " Tankstelle") == brand
assert not station_name("Eni OMV")
assert not station_name("Genial Boutique")

cars = main.cars.values()
sample = "OMV\nDiesel\n60,00 L x 1,500 EUR\nSumme 90,00 EUR\n12.10.2025"
dash = "193279 km"
f, ok = parse(sample, dash, cars)
assert ok and f["vehicle"] == "v"
for amount in ("55", "45"):
    assert not parse(sample.replace("60", amount), "", cars)[0]["vehicle"]
assert parse(sample.replace("Diesel", "Super"), "", cars)[0]["vehicle"] == "laguna"
assert not parse(sample.replace("90", "91"), dash, cars)[1]
assert not parse(sample, dash+"\n12345 km", cars)[1]


def photo(text):
    im = Image.new("RGB", (850, 130+75*len(text.splitlines())), "white")
    ImageDraw.Draw(im).multiline_text((60, 50), text, fill="black", spacing=20,
                                      font=ImageFont.load_default(size=52))
    out = BytesIO()
    im.save(out, "PNG")
    out.seek(0)
    return out, "test.png"


main.app.testing = True
main.history.latest = lambda api, car: {"date":"2025-10-10","km":192876 if car["key"]=="v" else car["km"]}
client = main.app.test_client()
def post(url, **data):
    return client.post(url, data=data, headers={"Origin": "http://localhost"}, follow_redirects=True)

assert client.get("/").status_code == 200
assert post("/scan", dash=photo(dash)).status_code == 200
assert not parse(sample, dash, cars, "iv")[0]["vehicle"]
page = post("/scan", receipt=photo(sample), dash=photo(dash))
assert page.status_code == 200
with main.db() as c:
    row = c.execute("SELECT * FROM scans").fetchone()
    print(row["raw"], row["fields"])
assert b'value="OMV"' in page.data and b"Vollbetankung" in page.data
assert client.get("/1/receipt").status_code == 200
f.update(action="draft", revision="0", full="on")
assert b"Entwurf gespeichert" in post("/1", **f).data
main.cars["v"]["id"] = 27
main.ready = True
with patch("lubelogger.requests.post") as mock:
    mock.side_effect = TimeoutError()
    f.update(action="send", revision="1")
    assert b"bertragung unklar" in post("/1", **f).data
    mock.side_effect = None
    mock.return_value.status_code = 200
    mock.return_value.json.return_value = {"success": True}
    f.update(revision="2")
    assert b"In LubeLogger gespeichert" in post("/1", **f).data
    assert mock.call_args.kwargs["params"]["vehicleId"] == 27
    assert mock.call_args.kwargs["data"]["Tags"] == "OMV"
    assert mock.call_args.kwargs["data"]["IsFillToFull"] == "true"
    assert mock.call_args.kwargs["data"]["Cost"] == "90,00"
    assert client.get("/1/dash").status_code == 404
    post("/1", **f)
    post("/scan", receipt=photo(sample))
    assert mock.call_count == 2
    main.cfg["auto_send"] = True
    with patch("ocr.read", side_effect=[sample, dash+"7", sample, dash+"7"]):
        post("/scan", receipt=photo("unclear"), dash=photo(dash))
    assert mock.call_count == 2
    with patch("ocr.read", side_effect=[sample, "193280 km"]), patch("ocr.classic", side_effect=[sample, "193280 km"]):
        post("/scan", receipt=photo("automatic"), dash=photo(dash))
    assert mock.call_count == 3
print("OK")
