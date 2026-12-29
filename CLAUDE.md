# Tesvor X500 ohne Cloud – Hinweise für Claude Code

ESPHome-Firmware für den Saugroboter, ein Docker-Container für die Karte und Vorlagen für Home Assistant.
Überblick: `README.md`.

## Befehle

    python3 -m unittest discover -v tests                       # Karten-Writer
    docker build -t tesvor-map:test docker/tesvor-map
    cd esphome && esphome config tesvor-x500-esp32s3.yaml       # braucht secrets.yaml aus der Vorlage

Die CI prüft bei jedem Push und Pull Request alle drei Firmware-Varianten und die WBR3-Firmware, beide Writer
und beide Images.

## Aufbau

- `esphome/`: drei Varianten (ESP32-S3 empfohlen, ESP32, ESP8266 als Originalmodul) mit demselben Parser.
- `docker/tesvor-map/`: `app/tesvor_map_writer.py` macht aus MQTT-Nachrichten Kartendateien, `app/map.html` zeigt sie.
- `homeassistant/`: Vorlagen, Skript und Dashboard.
- `docs/`: `protokoll.md` (UART), `hardware.md`, `flashen.md`, `betrieb.md`, `netzwerk.md`.
- `tools/`: Hilfsskripte für Protokollanalyse und ESPHome-Dashboard.
- `wbr3/`: eigene Variante für Geräte mit Tuya-WBR3-Modul (Firmware, Karten-Container, Protokoll), Beitrag von
  user98258 (Issue #1). Eigener Parser, eigenes Kartenformat; die Regel „in allen drei Varianten nachziehen“
  gilt dafür nicht. Nichts davon ist hier am Gerät geprüft.

## Regeln

- **Änderungen am Parser oder an den Befehlen in allen drei YAML-Varianten nachziehen.**
- Der Roboter spricht das WeBack-Protokoll (`AA …`). Geräte mit Tuya-WBR3 sprechen ein anderes (`55 AA …`),
  die Firmware hier passt dort nicht.
- **„Bestätigt“ nur schreiben, was am echten Gerät geprüft ist.** Eine Quittung des Roboters beweist keine Wirkung
  (Beispiel Saugstärke). Angaben anderer Nutzer mit Quelle kennzeichnen.
- Mehrere Roboter müssen möglich bleiben: Namen und Themen über `substitutions` und `TOPIC_ROOT`, nicht fest eintragen.
- Der Karten-Container startet ohne Internet. Abhängigkeiten gehören ins `Dockerfile`, nicht in den Startbefehl.
- **Nie ins Repo:** `secrets.yaml`, `.env` und Firmware-Dateien (`*.bin` enthält WLAN-Passwort und Schlüssel).
- Das Repo ist öffentlich: in Doku und Bildern nur Beispieldaten, Adressen aus `192.0.2.0/24`.
- Teile stammen aus einem anderen MIT-Projekt. `LICENSE-upstream` und die Hinweise darauf behalten.
- Code-Kommentare, Commits und Doku auf Deutsch.

## Veröffentlichung

Branch und Pull Request. Für eine Version oben in `CHANGELOG.md` den Abschnitt `## vX.Y.Z – JJJJ-MM-TT` ergänzen,
nach dem Merge Tag und GitHub-Release mit diesem Text. Nötige Schritte beim Aktualisieren (neue Einträge in
`secrets.yaml`, `docker compose up -d --build`) dort deutlich nennen.
