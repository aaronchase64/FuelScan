import re
from history import plausible
import subprocess
from datetime import datetime
from io import BytesIO
from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 52000000


def normalize(data):
    with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as im:
        if im.width * im.height > Image.MAX_IMAGE_PIXELS:
            raise ValueError()
        im.thumbnail((2600, 3200))
        out = BytesIO()
        ImageOps.exif_transpose(im).convert("RGB").save(out, "JPEG", quality=94)
        return out.getvalue()


def read(photo, mode):
    im = ImageOps.autocontrast(Image.open(BytesIO(photo)).convert("L"))
    if im.resize((1, 1)).getpixel((0, 0)) < 110:
        im = ImageOps.invert(im)
    buf = BytesIO()
    im.save(buf, "PNG")
    return subprocess.run(["tesseract", "stdin", "stdout", "-l", "deu+eng",
                           "--psm", str(mode)], input=buf.getvalue(),
                          capture_output=True, check=True, timeout=30).stdout.decode()


def unique(values):
    values = set(values)
    return values.pop() if len(values) == 1 else ""


STATIONS = ("Avanti", "Eni", "IQ", "Shell", "OMV", "Orlen", "JET", "BP",
            "Turmöl", "SOCAR", "Genol", "Diskont", "AVIA", "Agip", "Esso", "Aral")


def station_name(receipt):
    header = "\n".join(line for line in receipt.splitlines() if line.strip())
    header = "\n".join(header.splitlines()[:12]).casefold().replace("turmoel", "turmöl")
    return unique(brand for brand in STATIONS
                  if re.search(r"(?<!\w)" + re.escape(brand.casefold()) +
                               r"(?=\W|$|tankstelle\b)", header))


def parse(receipt, dash, vehicles, profile="", tolerance=15000, limit=1500):
    text = receipt.lower().replace(",", ".")
    dates = []
    for value in re.findall(r"\b\d{1,2}[./-]\d{1,2}[./-](?:20\d\d|\d\d)\b", text):
        try:
            dates.append(datetime.strptime(re.sub("[/-]", ".", value),
                         "%d.%m.%Y" if re.search(r"[./-]20[0-9]{2}$", value) else "%d.%m.%y").date().isoformat())
        except ValueError:
            pass
    liters = unique(re.findall(r"(?<![\d.])(\d{1,3}\.\d{1,3})[ \t]*l(?:iter|tr)?\b", text))
    totals = [m for line in text.splitlines()
              if re.search(r"\b(summe|gesamt|total|betrag|endbetrag|zahlbetrag|zu zahlen)\b", line)
              for m in re.findall(r"(?<![\d.-])(\d{1,4}\.\d{2})\b", line)]
    price = unique(totals or re.findall(r"(?<![\d.-])(\d{1,4}\.\d{2})\s*(?:€|eur)", text))
    rates = set(re.findall(r"(?<![\d.])([12]\.\d{3})\b", text))
    fuel = unique(f for f, pattern in [("Diesel", r"diesel|winterdiesel"),
                                      ("Benzin", r"\b(super|benzin|e5|e10|eurosuper|superplus)\b")]
                  if re.search(pattern, text))
    km = unique(re.findall(r"(?<![\d.,])(\d{4,7})\s*km\b(?!\s*/)", dash.lower()))
    choices = [v["key"] for v in vehicles if (not fuel or fuel in v["fuels"])
               and (not profile or profile == v["key"])
               and (not km or plausible(km, v, tolerance, limit))]
    if not (fuel or km or profile):
        choices = []
    fields = dict(date=unique(dates), liters=liters, price=price, fuel=fuel,
                  km=km, vehicle=unique(choices))
    verified = bool(all(fields.values()) and totals and len(rates) == 1 and
                    abs(float(liters)*float(next(iter(rates))) - float(price)) <= .011)
    fields["station"] = station_name(receipt)
    return fields, verified
