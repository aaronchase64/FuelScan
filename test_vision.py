"""Synthetic tests without photos, API credentials or network access."""
from unittest.mock import patch
import ocr
import vision

cars = [dict(key="a", fuels=["Diesel"], km=302000, live=True),
        dict(key="b", fuels=["Diesel"], km=150000, live=True)]
row = """ORLFH Unipetrol Slovak
Datum:2025-03-19
EFECTA DIESi
44.2300 L10782 83,60
CELKOM: 83,66"""
fields, verified = ocr.parse(row, "302149 km\n58469", cars)
assert not verified and fields["price_check"]
assert fields["station"] == "Orlen" and fields["date"] == "2025-03-19"
assert fields["fuel"] == "Diesel" and fields["liters"] == "44.23"
assert fields["price"] == "83.60" and fields["km"] == "302149"
assert fields["vehicle"] == "a"
assert not ocr.parse(row.split("\n",1)[1], "", cars)[0]["station"]
assert not ocr.parse(row, "302149 km\n302199 km", cars)[0]["km"]
assert not ocr.parse(row, "5846.9 km", cars)[0]["km"]
assert ocr.parse("42,00 Liter x 1,599\nGesamt 67,16", "", cars)[0]["price"] == "67.16"
assert ocr.parse("41,1200 L 71,11\nCelkom 71,11", "", cars)[0]["liters"] == "41.12"
assert ocr.parse("52,0000 L 88,99", "", cars)[0]["liters"] == "52.00"
print("Vision parser OK")
