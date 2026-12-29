# Änderungen

## v1.2.0 – 2026-12-29

Neue Variante für Geräte mit Tuya-WBR3-Modul.

- Neue Variante für den Tesvor X500 mit **Tuya-WBR3-Modul** im Ordner `wbr3/`: ESPHome-Firmware für einen
  ESP8266 anstelle des WBR3, eigener Karten-Container mit Fahrtenliste und Zeit-Slider und die
  Protokoll-Dokumentation. Beitrag von user98258 unter der MIT-Lizenz (Issue #1), an seinem Gerät geprüft,
  hier nicht nachgeprüft. Für bestehende Installationen mit ESP-12S ändert sich nichts.
- GitHub prüft auch die WBR3-Firmware und baut den zweiten Karten-Container; Tests für dessen Writer unter `tests/`.

## v1.1.1 – 2026-12-24

Karten-Container ohne Internet, MQTT mit Konto, neue Netzwerk-Doku.

- MQTT mit Konto: Alle drei Firmware-Varianten melden sich mit Benutzername und Passwort am Broker an.
  **Vor dem nächsten Kompilieren `mqtt_username` und `mqtt_password` in der eigenen `secrets.yaml` ergänzen**
  (Vorlage: `esphome/secrets.yaml.example`), sonst bricht ESPHome mit einem Fehler ab.
- Karten-Container startet ohne Internet: `paho-mqtt` und der Writer stecken jetzt in einem eigenen Image
  (`docker/tesvor-map/Dockerfile`), vorher wurde das Paket bei jedem Start nachgeladen. **Beim Aktualisieren
  einmal `docker compose up -d --build` ausführen**, auch nach künftigen Änderungen am Writer.
- Doku: Netzwerkbild mit allen Verbindungen und Ports (`docs/netzwerk.md`), der Weg von Befehlen und Karte zu
  Home Assistant, die optionale Anbindung über MQTT, dazu die NetPort-Datei zum Anpassen.
- Doku: Geräte mit Tuya-WBR3-Modul sprechen ein anderes Protokoll, die Firmware hier passt dort auch nach
  einem Tausch gegen ein ESP32-S3-Board nicht (vorher falsch beschrieben). Verweis auf die Dokumentation in Issue #1.
- Karten-Writer: Startet der Container mitten in einer Fahrt neu, wird die Route fortgesetzt (höchstens 1 Stunde alt);
  vorher begann die Karte wieder bei null. Ungültige MQTT-Nachrichten beenden den Writer nicht mehr. Tests unter `tests/`.
- Richtungstasten: Richtung senden, einstellbare Zeit warten („Richtungsschritt", 0,3–5 s, Standard 1,5 s,
  neue Number-Entität), dann Neutral. Vorher kamen Richtung und Neutral in einem Paket, der Roboter
  ruckte nur kurz an.
- Saugstärke: Befehle werden quittiert, aber nicht umgesetzt (Hörtest 27.10.2026 ohne Unterschied, kein
  Statusbyte). Aus der vacuum-Vorlage entfernt; die ESPHome-Auswahl bleibt nur für Versuche.
- README: Abschnitt „Kompatible Geräte"; der Mamibot EXVAC660 läuft laut einem Nutzer unverändert (Issue #3).
- GitHub prüft bei jeder Änderung die ESPHome-Konfiguration aller drei Varianten und baut das Karten-Image.

## v1.1.0 – 2026-10-22

Mehrgeräte-Fähigkeit und Beschriftung „Route".

- Firmware: `substitutions` für `name`, `friendly_name` und `topic_prefix`; die MQTT-Themen im
  Parser folgen dem Präfix. Je Roboter genügt eine Kopie mit drei geänderten Zeilen.
- Karten-Writer: bedient beliebig viele Roboter (`<TOPIC_ROOT>/+/…`), je Gerät ein Ordner mit
  `current.json`, `archive/` und Index, dazu `devices.json`; alte Einzelgerät-Daten werden beim
  Start automatisch nach `<DEFAULT_DEVICE>/` verschoben. Neue Variablen `TOPIC_ROOT`,
  `DEFAULT_DEVICE`, `DEVICE_NAMES`.
- Kartenseite: Geräteauswahl (nur sichtbar bei mehreren Geräten, `?device=` wählt vor),
  Beschriftung „Route Donnerstag 22.10. 19:59 (138 Punkte)" und „Aktuelle Route".
- Start-Skript: geräteunabhängig, das Gerät wird aus der Taste abgeleitet.

## v1.0.2 – 2026-10-22

- Kartenseite: Archivkarten heißen jetzt „Karte Montag 22.10. 15:00 (748 Punkte)" statt Dateiname.
- Writer: Index enthält Startzeit und Punktzahl je Archiv (Grundlage für die Beschriftung).
- Dashboard: Kantenreinigung mit Rahmen-Symbol (mdi:border-outside), „Orten"-Umleitung entfernt.

## v1.0.1 – 2026-10-22

Kartenseite (`docker/tesvor-map/app/map.html`):

- Statuszeile „Letzter Punkt" liegt nicht mehr über dem Canvas, sondern als normales Element unter der Karte.
- Vor dem Zeichnen wird die Bounding Box aller Punkte berechnet; einheitlicher Maßstab, ~5 % Rand, mittig.
- Canvas-Höhe folgt dem Container (ResizeObserver) statt fester Pixel- oder vh-Höhe; passt sich dem iframe an.
- Linien nur noch zwischen aufeinanderfolgenden Punkten gleichen Typs, keine Verbindung über Segmentgrenzen.

## v1.0.0 – 2026-10-22

Erste Veröffentlichung, Stand des laufenden Umbaus.

- Firmware: drei Varianten (ESP-12S-Originalmodul, NodeMCU-ESP32, ESP32-S3) mit gemeinsamem
  Parser. Gegenüber upstream: Zustand 0x07 (Station, Ladepause) als „docked", Akkuwert auch auf
  der Station, Optionen auf Deutsch, Logger-Level zur Laufzeit umschaltbar, Kartenpuffer 400 Punkte
  auf ESP32, OTA über den API-Schlüssel.
- Karten-Writer als Docker-Compose-Stack mit `.env`, Archiv auf 30 Fahrten begrenzt.
- Home Assistant: Template-`vacuum`, deutsche Klartext-Sensoren, Start-Skript (Stopp weckt den
  Roboter an der Station), Dashboard-Sektion mit vacuum-card und Routen-Karte.
- Doku: Hardware (ESP-12S-Pinbelegung mit Foto, ESP32-S3-Verdrahtung), Backup und Flashen,
  Protokoll inkl. eigener Befunde, Betrieb und Fallen.
