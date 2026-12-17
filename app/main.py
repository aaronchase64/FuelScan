import hashlib
import json
import re
import sqlite3
import threading
from contextlib import closing
from datetime import date
from pathlib import Path

import yaml
from flask import Flask, abort, redirect, render_template, request, Response
import ocr
import dashboard
import history
from lubelogger import submit

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024**2
cfg = yaml.safe_load(Path("/config/config.yaml").read_text(encoding="utf-8-sig"))
api = cfg["lubelogger"]
cars = {v["key"]: v for v in cfg["vehicles"]}
ids = [v["id"] for v in cars.values()]
ready = bool(api.get("api_key") and api["api_key"] != "CHANGE_ME"
             and api["url"].startswith(("http://", "https://"))
             and len(set(ids)) == len(ids) == len(cfg["vehicles"]) > 0
             and all(type(i) is int and i > 0 for i in ids))
lock = threading.Lock()
limit = int(cfg.get("max_trip_km", 1500))


def db():
    conn = sqlite3.connect("/data/scans.db", isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


with closing(db()) as con:
    con.execute("""CREATE TABLE IF NOT EXISTS scans (
        id INTEGER PRIMARY KEY AUTOINCREMENT, fingerprint TEXT UNIQUE,
        fields TEXT, receipt BLOB, dash BLOB, raw TEXT, status TEXT, note TEXT,
        revision INTEGER DEFAULT 0)""")
    con.execute("UPDATE scans SET status='open', note='Versand unterbrochen. Zuerst LubeLogger prüfen.' WHERE status='sending'")


@app.before_request
def protect():
    if request.method == "POST" and request.headers.get("Origin") != request.host_url.rstrip("/"):
        abort(403)


@app.after_request
def private(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.get("/")
@app.get("/<int:i>")
def home(i=None):
    with closing(db()) as c:
        rows = c.execute("SELECT id,fields,status FROM scans WHERE status!='sent' ORDER BY id DESC").fetchall()
        current = c.execute("SELECT id,fields,status,note,raw,revision,dash IS NOT NULL AS has_dash FROM scans WHERE id=?", (i,)).fetchone()
    return render_template("index.html", rows=[(r["id"], json.loads(r["fields"])) for r in rows],
                           item=current, f=json.loads(current["fields"]) if current else {},
                           cars=history.references(api, cars, ready), limit=limit, stations=ocr.STATIONS, ready=ready, auto=ready and cfg["auto_send"])


@app.get("/<int:i>/<kind>")
def photo(i, kind):
    if kind not in ("receipt", "dash"):
        abort(404)
    with closing(db()) as c:
        row = c.execute(f"SELECT {kind} FROM scans WHERE id=?", (i,)).fetchone()
    if not row or not row[0]:
        abort(404)
    return Response(row[0], mimetype="image/jpeg")


@app.post("/scan")
def scan():
    with lock:
        try:
            receipt = ocr.normalize(request.files["receipt"].read()) if request.files.get("receipt") else None
            dash = ocr.normalize(request.files["dash"].read()) if request.files.get("dash") else None
            if not (receipt or dash):
                return "Bitte mindestens ein Foto wählen.", 400
        except Exception:
            return "Foto nicht lesbar. Bitte JPEG, PNG oder WebP bis 52 Megapixel wählen.", 400
        profile, score, ref = dashboard.match(dash)
        if profile not in cars:
            profile = ""
        tolerance = cfg["km_tolerance"]
        refs = history.references(api, cars, ready)
        def analyze(raw, meter):
            return ocr.parse(raw, meter, refs.values(), profile, tolerance, limit)
        def cropped():
            if profile and score >= .8:
                km = dashboard.digits(dash, ref)
                if km and abs(int(km)-refs[profile]["km"]) <= tolerance:
                    return km
            return ""
        if not receipt:
            km = cropped()
            if not km:
                try:
                    guess, _ = analyze("", ocr.read(dash, 11))
                    if guess["vehicle"]:
                        km = guess["km"]
                        profile = guess["vehicle"]
                except Exception:
                    app.logger.exception("Tachotest")
            refdata = refs.get(profile)
            delta = int(km)-refdata["km"] if km and refdata and refdata["live"] else None
            return render_template("result.html", car=cars[profile]["name"] if profile else "",
                                   km=km, ref=refdata, delta=delta, limit=limit)
        key = hashlib.sha256(receipt).hexdigest()
        with closing(db()) as c:
            old = c.execute("SELECT id FROM scans WHERE fingerprint=?", (key,)).fetchone()
            if old:
                return redirect(f"/{old[0]}")
        raw = meter = ""
        verified = False
        note = "Bitte die Werte mit den Fotos vergleichen."
        try:
            raw = ocr.read(receipt, 6)
            meter = ocr.read(dash, 11) if dash else ""
            f, verified = analyze(raw, meter)
            if profile:
                note = "Instrument ähnelt " + cars[profile]["name"] + ". Bitte die Werte prüfen."
                if not f["vehicle"]:
                    note = "Bild, Kraftstoff oder Kilometerstand widersprechen sich. Bitte manuell prüfen."
                    if f["fuel"] in refs[profile]["fuels"] and f["km"]:
                        f["vehicle"] = profile
                elif not f["km"]:
                    f["km"] = cropped()
            if f.get("price_check"):
                note = "Die Beträge auf dem Beleg weichen voneinander ab. Der Vorschlag stammt aus der Tankzeile. Bitte den Preis prüfen."
            if not f["vehicle"] and f["km"] and not profile:
                nearby = [k for k, v in refs.items() if v["live"]
                          and abs(int(f["km"])-v["km"]) <= limit
                          and (not f["fuel"] or f["fuel"] in v["fuels"])]
                if len(nearby) == 1:
                    f["vehicle"] = nearby[0]
                    verified = False
            if verified and cfg["auto_send"] and ready:
                check = analyze(ocr.classic(receipt, 11), ocr.classic(dash, 6))
                verified = check == (f, True)
        except Exception:
            app.logger.exception("OCR")
            f, _ = analyze(raw, meter)
            verified = False
            note = "OCR unvollständig. Bitte fehlende Werte ergänzen."
        f["full"] = str(cfg["full_tank"]).lower()
        with closing(db()) as c:
            i = c.execute("""INSERT INTO scans(fingerprint,fields,receipt,dash,raw,status,note)
                          VALUES(?,?,?,?,?,'open',?)""",
                          (key, json.dumps(f), receipt, dash, raw+"\n\n"+meter, note)).lastrowid
        if verified and ready and cfg["auto_send"] and refs[f["vehicle"]]["live"]:
            save(i, f, 0, True)
        return redirect(f"/{i}")


def validate(f):
    if not re.fullmatch(r"[\w.&+\-]{0,40}", f.get("station", "")):
        return "Bitte die Tankstelle als einen Tag ohne Leerzeichen eingeben."
    try:
        if not date(2000, 1, 1) <= date.fromisoformat(f["date"]) <= date.today():
            return "Datum prüfen."
        if f["vehicle"] not in cars or f["fuel"] not in cars[f["vehicle"]]["fuels"]:
            return "Fahrzeug und Kraftstoff prüfen."
        if not re.fullmatch(r"[0-9]{1,7}", f["km"]) or int(f["km"]) < 1:
            return "Kilometerstand prüfen."
        for k, digits in [("price", 2), ("liters", 4)]:
            if not re.fullmatch(r"\d{1,4}(\.\d{1," + str(digits) + "})?", f[k]) or float(f[k]) <= 0:
                return "Liter und Gesamtpreis prüfen."
        if not .5 <= float(f["price"])/float(f["liters"]) <= 4 or float(f["liters"]) > 200:
            return "Unplausible Menge oder Preis pro Liter."
    except (ValueError, KeyError):
        return "Bitte alle Felder prüfen."
    return ""


def save(i, f, rev, send, override=False):
    note = validate(f) if send else "Entwurf gespeichert."
    if send and not ready:
        note = "Bitte zuerst die LubeLogger-Verbindung konfigurieren."
    if not note:
        last = history.latest(api, cars[f["vehicle"]])
        issue = history.warning(f, last, limit)
        if issue and not override:
            f["review_km"] = True
            note = issue + " Zum Senden die Abweichung ausdrücklich bestätigen."
    with closing(db()) as c:
        c.execute("BEGIN IMMEDIATE")
        if not note:
            for row in c.execute("SELECT fields FROM scans WHERE status IN ('sent','sending')"):
                old = json.loads(row[0])
                if old["vehicle"] == f["vehicle"] and int(old["km"]) == int(f["km"]):
                    note = "Für dieses Auto und diesen Kilometerstand wurde bereits ein Eintrag gesendet oder gestartet."
                    break
        changed = c.execute("""UPDATE scans SET fields=?,note=?,status=?,revision=revision+1
                           WHERE id=? AND revision=? AND status='open'""",
                           (json.dumps(f), note, "open" if note else "sending", i, rev)).rowcount
        c.commit()
        if not changed or note:
            return
        try:
            note = submit(api, dict(f, vehicle=cars[f["vehicle"]]["id"]))
        except Exception:
            note = "Übertragung unklar. Vor erneutem Senden bitte LubeLogger prüfen."
        if note:
            c.execute("UPDATE scans SET note=?,status='open' WHERE id=?", (note, i))
        else:
            c.execute("UPDATE scans SET status='sent',receipt=NULL,dash=NULL,raw='' WHERE id=?", (i,))


@app.post("/<int:i>")
def edit(i):
    rev = int(request.form["revision"])
    action = request.form["action"]
    if action == "delete":
        with closing(db()) as c:
            c.execute("DELETE FROM scans WHERE id=? AND revision=? AND status='open'", (i, rev))
        return redirect("/")
    f = {k: request.form.get(k, "").strip().replace(",", ".")[:40]
         for k in ("vehicle", "fuel", "km", "date", "price", "liters")}
    f["full"] = str("full" in request.form).lower()
    f["station"] = "-".join(request.form.get("station", "").split())[:40]
    override = False
    if "override" in request.form:
        with closing(db()) as c:
            row = c.execute("SELECT fields FROM scans WHERE id=? AND revision=?", (i, rev)).fetchone()
        old = json.loads(row[0]) if row else {}
        override = old.get("review_km") and all(old.get(k)==f[k] for k in ("vehicle","km","date"))
    save(i, f, rev, action == "send", override)
    return redirect(f"/{i}")
