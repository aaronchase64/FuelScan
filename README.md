# FuelScan

Lokale Web-App für Tankbelege und digitale Kilometeranzeigen. Ein Container mit RapidOCR (PP-OCRv4), Tesseract, Flask und SQLite. Keine Cloud, kein openHAB und keine Modell-Downloads zur Laufzeit.

## Heimserver

Für CasaOS zuerst `docker build -t fuelscan:local .` ausführen und in `casaos.yml` die Beispiel-IP 192.168.1.123 ersetzen. Konfiguration und Daten liegen dort unter `/DATA/AppData/fuelscan/`. Für normales Docker Compose gelten die folgenden Schritte.

1. Projektordner ohne lokale Testdaten auf den Docker-Server kopieren. Zuerst `config/config.example.yaml` als `config/config.yaml` kopieren. In config/config.yaml die LubeLogger-Basisadresse ohne /api eintragen. Der Name lubelogger funktioniert nur bei gemeinsamem Docker-Netz. Alternativ die vom Container erreichbare LAN-Adresse mit Port verwenden.
2. Unter /api in der eigenen LubeLogger-Installation die Fahrzeug-IDs über GET /api/vehicles nachsehen. Bei jedem Fahrzeug id: null durch id: 123 mit der tatsächlichen positiven Zahl ersetzen. Die drei IDs müssen verschieden sein. key bleibt unverändert. Ohne vollständige Einrichtung bleibt der Versand gesperrt. Einen API-Schlüssel mit Editor-Rechten verwenden. Die Datei geheim halten.
3. decimal passend zur LubeLogger-Serverkultur setzen, für Österreich normalerweise ',' und für US-Englisch '.'. LubeLogger muss Kilometer, Liter und Gesamtpreis verwenden. Erst einen echten Vorgang manuell übertragen und dort Datum, Menge, Tachostand und Gesamtpreis kontrollieren. Falsche Dezimaltrennzeichen können Beträge vervielfachen.
4. Für Heimnetz-Zugriff eine .env im Projektordner mit BIND_IP=192.168.1.123 anlegen und die Beispieladresse durch die LAN-IP des Docker-Hosts ersetzen. Ohne .env ist nur der Docker-Host über 127.0.0.1 erreichbar. Die App hat keine Anmeldung. Nur für vertrauenswürdige Geräte freigeben, per Firewall einschränken und keine Portweiterleitung einrichten. Für geschützte Übertragung HTTPS verwenden.
5. Im Projektordner `docker compose up -d --build` ausführen. Im Handy-Browser http://SERVER-IP:8088 öffnen. Nach YAML-Änderungen `docker compose restart`, nach .env-Änderungen `docker compose up -d`. Docker muss beim Booten starten. Ein Gunicorn-Worker ist vorgesehen.

## Erkennung

- Tankbeleg möglichst gerade und ohne Schatten, Tacho eng auf die Gesamt-km zuschneiden. Keine Tageskilometer oder Reichweite im Ausschnitt. JPEG, PNG oder WebP, bis 52 Megapixel je Bild. Bei HEIC zuerst als JPEG exportieren.
- Laguna ist als Benziner, Espace IV und V sind vorläufig als Diesel eingetragen. Keine Mengengrenze. Bei km stehen ungefähre Vergleichswerte. Regelmäßig aktualisieren, insbesondere nach 15.000 km. Unpassende Werte verhindern den automatischen Vorschlag. Die manuelle Korrektur bleibt möglich.
- Nur ein Tachofoto hochladen startet einen Test ohne Speicherung. Mit Beleg wird ein Entwurf erstellt. Für ein möglichst gutes Ergebnis das Instrument wie auf den Referenzfotos aufnehmen. Spiegelungen und Überbelichtung vermeiden.
- app/profiles.json enthält kompakte Kantenmuster aus einem Laguna-, vier Espace-IV- und acht Espace-V-Fotos. Der Bildvergleich sucht ähnliche Muster. Für sehr ähnliche Ansichten prüft der Tachotest den passenden Ausschnitt. Die App wertet beim IV auch sieben Leuchtsegmente pro Ziffer aus. Bei einem Belegscan wird zuerst der gesamte Tacho mit OCR gelesen. Werte aus dem Ausschnitt erfordern manuelle Freigabe. Für den Laguna gibt es bislang nur ein Referenzbild. Unbekannte Cockpits können einem Espace ähneln.
- auto_send bleibt zunächst false. Bei true können zwei übereinstimmende Erkennungen mit eindeutigem Fahrzeug, Datum, km, Betrag, Menge und passender Literpreisrechnung direkt buchen. OCR kann sich zweimal gleich irren. Vor dem Versand prüft FuelScan den Kilometerstand anhand der letzten Tankfüllung in LubeLogger. Automatik nur bei passenden Tankgewohnheiten verwenden. full_tank ist die Vorgabe für Volltanken, MissedFuelUp ist immer false.
- Den Browser bis zur Antwort geöffnet lassen. Fehlende Werte manuell ergänzen. Offene Entwürfe mit Fotos liegen im Ordner data. Nach bestätigter Übertragung entfernt die App die Bilder und den OCR-Text aus dem Datensatz. Buchungswerte und Bildprüfsumme bleiben zum lokalen Duplikatschutz. Identische Belegbilder öffnen denselben Eintrag. Bei unklarer Übertragung zuerst in LubeLogger nachsehen und einen bereits gebuchten Entwurf verwerfen.
- API-Dokumentation unter https://docs.lubelogger.com/Advanced/API/

## Test nach dem Build (PowerShell)

```powershell
docker build -t fuelscan:local .
foreach ($test in "test_history.py","test_vision.py","test_scan.py") {
    Get-Content -Raw $test | docker run --rm -i --network none --tmpfs /data -v "${PWD}/config/config.example.yaml:/config/config.yaml:ro" fuelscan:local python3 -
}
```

Der Test nutzt die Beispielkonfiguration, isolierte Daten, generierte Fotos und simulierte API-Antworten.


## Tankstelle und Vollbetankung

FuelScan sucht in den ersten zwölf nicht leeren Belegzeilen nach bekannten Marken. Bei mehreren Treffern oder unbekannter Marke bleibt das Feld leer. Vor dem Senden kann die Tankstelle ergänzt, geändert oder entfernt werden. Die App sendet sie als einen LubeLogger-Tag und ersetzt Leerzeichen durch Bindestriche. Die Checkbox Vollbetankung steuert IsFillToFull. Die Voreinstellung kommt aus full_tank.

## Kilometervergleich

Beim Öffnen und Scannen liest FuelScan die letzte Tankfüllung je Fahrzeug aus LubeLogger. Am selben Tag gilt der höchste Kilometerstand. Für die Erkennung gelten 1 bis 1500 km seit der letzten Tankfüllung. Optional max_trip_km auf oberster Ebene der config/config.yaml einstellen und FuelScan neu starten. km_tolerance gilt nur für die groben Ersatzwerte bei fehlender Historie. Unmittelbar vor dem Versand fragt FuelScan das gewählte Auto erneut ab. Bei fehlender Historie, älterem Datum oder auffälligem Kilometerstand bleibt der Entwurf offen. Nach manueller Prüfung kann man die Warnung bestätigen.

## Lokale Bilderkennung


FuelScan verwendet RapidOCR mit PP-OCRv4 über ONNX Runtime. Das Modell läuft im Container auf der CPU. Die Gewichte kommen beim Bau über das Python-Paket ins Image. Keine Übertragung von Bildern an einen externen Dienst. Tesseract bleibt als Ersatz und zur unabhängigen Gegenprüfung für den automatischen Versand erhalten.

Die Erkennung gruppiert Textfelder nach ihrer Position. Die Literzahl und der Betrag aus der Tankzeile werden mit der Gesamtsumme verglichen. Bei widersprüchlichen Summen bleibt der Entwurf offen. Auch slowakische Belege mit CELKOM, ISO-Datum und vier Nachkommastellen werden unterstützt. Bitte den vollständigen Beleg mit Kopf und die gesamte Kilometeranzeige inklusive km aufnehmen. Eine abgeschnittene Tankstellenmarke kann leer bleiben.

Nach einem Update das Docker-Image neu bauen. Bereits gespeicherte Entwürfe behalten ihre bisherigen Werte. Für den Test eines anderen Bildes bleibt die automatische Freigabe mit auto_send: false deaktiviert.
