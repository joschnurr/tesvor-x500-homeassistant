# Netzwerk: wer spricht mit wem

![Verbindungen zwischen Browser, Home Assistant, ESPHome, Roboter, MQTT-Broker und Karten-Container](bilder/netzwerk.png)

Alle Adressen und Namen sind **erfundene Beispiele** (`192.0.2.0/24` ist für Dokumentation reserviert).
Home Assistant, ESPHome-Dashboard, MQTT-Broker und `tesvor-map` dürfen auch auf demselben Rechner
laufen. Der Pfeil zeigt vom Gerät, das die Verbindung aufbaut, zum Ziel.

| Von | Nach | Port | Wofür |
|---|---|---|---|
| Browser / App | Home Assistant | 8123/TCP | Bedienung, Dashboard mit Karte |
| Home Assistant | Roboter | 6053/TCP | ESPHome-API: Steuerung und Zustand, verschlüsselt |
| Roboter | MQTT-Broker | 1883/TCP | Pfadpunkte und Status (`tesvor/x500/…`) |
| `tesvor-map` | MQTT-Broker | 1883/TCP | liest die Pfadpunkte aller Roboter |
| Home Assistant | MQTT-Broker | 1883/TCP | **optional**, siehe [Home Assistant und MQTT](#home-assistant-und-mqtt) |
| Browser / App | ESPHome-Dashboard | 6052/TCP | nur zum Einrichten und Aktualisieren |
| ESPHome-Dashboard | Roboter | 3232/TCP (ESP8266: 8266) | Firmware-Update über WLAN |
| ESPHome-Dashboard | Roboter | 6053/TCP | Live-Log |
| ESPHome-Dashboard | Internet | 443/TCP | Bibliotheken beim Kompilieren |

- **Roboter und Karten-Container brauchen im Betrieb kein Internet.** Der Roboter lässt sich im Router
  sperren, solange er MQTT-Broker, Home Assistant und ESPHome-Dashboard erreicht. Nur das Bauen des
  Container-Images lädt einmalig aus dem Netz.
- Liegt der Roboter in einem eigenen WLAN oder VLAN, müssen 6053 und 3232 zum Roboter sowie 1883 vom
  Roboter zum Broker erlaubt sein. Die automatische Erkennung (mDNS) geht meist nicht über Netzgrenzen,
  dann den Roboter in ESPHome und Home Assistant mit fester IP eintragen.

## Wie Befehle und Karte zu Home Assistant kommen

```mermaid
flowchart LR
  HP["Hauptplatine<br/>des Roboters"]
  ESP["ESP im Roboter<br/>(ESPHome)"]
  HA["Home Assistant"]
  MQTT["MQTT-Broker"]
  MAP["tesvor-map"]
  WWW[("Ordner<br/>www/tesvor-map")]
  B["Browser / App"]

  HA -- "Befehle, 6053" --> ESP
  ESP -- "Zustand, Akku, Fehler<br/>(dieselbe Verbindung)" --> HA
  ESP <-- "UART-Kabel" --> HP
  ESP -- "Pfadpunkte, 1883" --> MQTT
  MQTT -- "Pfadpunkte" --> MAP
  HA <-. "optional: Zustand und<br/>Befehle über MQTT, 1883" .-> MQTT
  MAP -. "schreibt Dateien" .-> WWW
  WWW -. "liest Dateien" .-> HA
  HA -- "Dashboard mit Karte, 8123" --> B
```

- **Steuerung:** Home Assistant öffnet die Verbindung zum Roboter (ESPHome-API, Port 6053) und hält sie
  offen. Darüber gehen die Befehle hin und Zustand, Akkustand und Fehler zurück. Der ESP übersetzt sie
  in das UART-Protokoll der Hauptplatine. MQTT ist dafür nicht nötig.
- **Karte:** Der Roboter sendet die Pfadpunkte per MQTT. `tesvor-map` macht daraus Dateien
  (`current.json` und je Fahrt ein Archiv) im Ordner `www/tesvor-map` von Home Assistant. Home Assistant
  liefert diesen Ordner unter `/local/tesvor-map/` aus, das Dashboard bindet dort `map.html` ein.
- Zwischen `tesvor-map` und Home Assistant gibt es also **keine Netzwerkverbindung**, nur den gemeinsamen
  Ordner. Im Netzwerkbild oben steht das deshalb als Bemerkung im Kasten. Laufen beide auf verschiedenen
  Rechnern, muss der Ordner als Netzlaufwerk eingebunden sein.

Fällt MQTT oder `tesvor-map` aus, lässt sich der Roboter weiter steuern, nur die Karte bleibt stehen.

### Home Assistant und MQTT

Die Vorlagen aus diesem Repository kommen **ohne** MQTT in Home Assistant aus, alles läuft über die
ESPHome-API. Der Roboter stellt Zustand und Tasten aber zusätzlich beim Broker bereit. Ist in Home
Assistant die MQTT-Integration eingerichtet, verbindet sie sich ebenfalls mit dem Broker (Port 1883) und
kann sie nutzen:

| Richtung | Thema | Inhalt |
|---|---|---|
| Roboter → Home Assistant | `tesvor/x500/status` | `online` / `offline` |
| Roboter → Home Assistant | `tesvor/x500/state` | `cleaning`, `charging`, `docked` … |
| Roboter → Home Assistant | `tesvor/x500/sensor/battery/state` | Akkustand in % |
| Home Assistant → Roboter | `tesvor/x500/button/<taste>/command` | `PRESS`, z. B. für `smart_cleaning`, `stop`, `go_charge` |

Beispiel für `configuration.yaml`:

```yaml
mqtt:
  sensor:
    - name: "Tesvor Akku (MQTT)"
      unique_id: tesvor_x500_akku_mqtt
      state_topic: tesvor/x500/sensor/battery/state
      availability_topic: tesvor/x500/status
      unit_of_measurement: "%"
      device_class: battery
  button:
    - name: "Tesvor zur Station (MQTT)"
      unique_id: tesvor_x500_station_mqtt
      command_topic: tesvor/x500/button/go_charge/command
      payload_press: PRESS
      availability_topic: tesvor/x500/status
```

- Von allein legt Home Assistant diese Entitäten nicht an: In der Firmware steht `discovery: false`, damit
  nicht jede Entität doppelt erscheint (über ESPHome und über MQTT).
- Die Karte kommt auch mit MQTT-Integration über den Ordner, nicht direkt vom Broker.
- Alle Themen stehen in [betrieb.md](betrieb.md#mqtt-direkt).

## An das eigene Netz anpassen

Das Bild stammt aus [NetPort Doku](https://github.com/joschnurr/NetPort-Doku). Die Datei
[`netzwerk.netport.json`](netzwerk.netport.json) herunterladen, unter
<https://joschnurr.github.io/NetPort-Doku/> mit „Öffnen“ laden und eigene Adressen eintragen. Das
Programm läuft nur im Browser und überträgt keine Daten. Die ausgefüllte Datei zeigt den Aufbau des
eigenen Netzes und gehört nicht in ein öffentliches Repository.
