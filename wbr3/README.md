# Variante: Tesvor X500 mit Tuya-WBR3-Modul

Beitrag von [user98258](https://github.com/user98258), übernommen mit Erlaubnis unter der MIT-Lizenz
([Issue #1](https://github.com/joschnurr/tesvor-x500-homeassistant/issues/1)). **Der Autor hat alles an seinem
eigenen Roboter geprüft. Hier im Repository ist nichts davon am Gerät nachgeprüft.** Rückmeldungen gern als Issue.

Manche X500 tragen statt des ESP-12S (WeBack) ein **Tuya WBR3** (Realtek RTL8720CF). Ihre Hauptplatine spricht
das Tuya-MCU-Protokoll (`55 AA …`), nicht das WeBack-Protokoll (`AA …`). Die Firmware und der Karten-Container
im Rest des Repositorys passen dort nicht. Dieser Ordner enthält alles, was der Autor stattdessen verwendet.

| Datei | Inhalt |
|---|---|
| [protokoll.md](protokoll.md) | Analyse von Modul und Protokoll: Startablauf, Befehle, Datenpunkte, Kartenformat, Auslesen des Moduls |
| [esphome/tesvor-x500-wbr3.yaml](esphome/tesvor-x500-wbr3.yaml) | ESPHome-Firmware für einen ESP8266 anstelle des WBR3 |
| [tesvor-map/](tesvor-map/) | Karten-Writer (Docker) und Kartenseite `map.html` mit Fahrtenliste und Zeit-Slider |

## Erkennen

| | ESP-12S (WeBack) | WBR3 (Tuya) |
|---|---|---|
| Aufdruck auf dem Modul | ESP-12S | WBR3 |
| Daten vom Roboter (115200 Baud) | `AA 1C 06 …` | `55 AA 03 …` |
| Ordner | `esphome/`, `docker/tesvor-map/` | `wbr3/` |

## Hardware

Das WBR3 wird ausgelötet und durch einen **ESP8266** ersetzt (beim Autor ein ESP-12E, weil er noch einen hatte).
Der Roboter hängt an UART0 (TX GPIO1, RX GPIO3, 115200 Baud). Deshalb gibt der ESP keine Logs über die serielle
Schnittstelle aus, sondern nur über die ESPHome-API und MQTT.

Wer das Originalmodul vorher sichern will, findet Hinweise in [Issue #1](https://github.com/joschnurr/tesvor-x500-homeassistant/issues/1#issuecomment-8007102586):
Das Modul muss ganz abgelötet werden, Auslesen mit
`ltchiptool flash read -d /dev/ttyUSB0 realtek-ambz2 wbr3-originalimage.bin`. Das Abbild enthält Schlüssel des
Moduls und gehört nicht ins Netz.

Zum Anschluss und Flashen allgemein: [docs/hardware.md](../docs/hardware.md) und [docs/flashen.md](../docs/flashen.md),
dort mit dem ESP-12S beschrieben.

## Firmware

1. `esphome/tesvor-x500-wbr3.yaml` ins ESPHome-Dashboard laden.
2. `secrets.yaml` nach der gemeinsamen Vorlage [esphome/secrets.yaml.example](../esphome/secrets.yaml.example) anlegen.
   Gebraucht werden `wifi_ssid`, `wifi_password`, `ap_password`, `mqtt_broker`, `mqtt_username`, `mqtt_password`
   und `tesvor_api_key`.
3. Kompilieren und flashen.

Die Firmware bildet das Tuya-Modul selbst nach: Heartbeat, Produktinfo, Arbeitsmodus, Netzstatus „mit Cloud
verbunden“ (erst dann schickt der Roboter Kartendaten), Zeit- und WLAN-Anfragen. Jeder Datenpunkt landet zusätzlich
unter `<topic_prefix>/dp/<nr>` auf MQTT, die Kartenpakete roh unter `<topic_prefix>/map/raw`.

Entitäten (Auszug): Tasten wie in der WeBack-Variante (`Smart Cleaning`, `Edge Cleaning`, `Spot Cleaning`,
`Go Charge`, `Start`, `Stop`, Richtungstasten), dazu `Aufwecken`, `Standby`, Sensoren für Zustand, Akku, Fläche,
Reinigungsdauer, letzte Reinigung, Saugstärke als Auswahl und ein Schalter für Töne. Zum Erforschen gibt es
„Test-DP senden“ und „Alle DPs abfragen“. Die Bedeutung der Datenpunkte steht in [protokoll.md](protokoll.md),
Abschnitt 7.

Laut Autor sind die Tasten- und Zustandsnamen so gewählt, dass die Vorlagen aus [homeassistant/](../homeassistant/)
weiter passen. Geprüft ist das hier nicht.

## Karte

Das Kartenformat ist ein anderes als bei WeBack: Rasterzellen von etwa 20 cm mit Roboterposition, Wand/Hindernis,
gereinigter Fläche und Ladestation. Der Writer schreibt je Fahrt eine Datei und eine Übersicht:

```
<www/tesvor-map-wbr3>/index.json          alle Fahrten, neueste zuerst
<www/tesvor-map-wbr3>/runs/<start>_s<id>.json
<www/tesvor-map-wbr3>/map.html            Kartenseite
```

1. In `tesvor-map/` die Datei `.env.example` nach `.env` kopieren und Broker, `TOPIC_PREFIX` und den Zielordner
   eintragen. Der Zielordner ist ein Ordner unter `www/` im Konfigurationsverzeichnis von Home Assistant.
2. `docker compose up -d --build`
3. `app/map.html` einmalig in den Zielordner kopieren.
4. In Home Assistant als Webseiten-Karte einbinden: `/local/tesvor-map-wbr3/map.html`, mit `?compact` ohne Kopfzeile.

Alte Fahrten lassen sich aus ESPHome-Logs nachträglich einlesen (Zeilen `<<< 55 AA …` bei Logger-Level DEBUG):

    python3 app/tesvor_map_writer.py --out /pfad/zum/zielordner --import-log mitschnitt.log --date 2026-12-05

## Mehrere Roboter

Je Roboter eine Kopie der YAML mit eigenen `substitutions` (`name`, `friendly_name`, `topic_prefix`) und ein
eigener Karten-Container: den Ordner `tesvor-map/` kopieren und in dessen `.env` `CONTAINER_NAME`, `TOPIC_PREFIX`
und `HA_WWW_TESVOR` ändern. Anders als der WeBack-Writer bedient ein Container hier nur einen Roboter.
