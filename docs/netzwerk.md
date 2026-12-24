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
| Browser / App | ESPHome-Dashboard | 6052/TCP | nur zum Einrichten und Aktualisieren |
| ESPHome-Dashboard | Roboter | 3232/TCP (ESP8266: 8266) | Firmware-Update über WLAN |
| ESPHome-Dashboard | Roboter | 6053/TCP | Live-Log |
| ESPHome-Dashboard | Internet | 443/TCP | Bibliotheken beim Kompilieren |

- **Roboter und Karten-Container brauchen im Betrieb kein Internet.** Der Roboter lässt sich im Router
  sperren, solange er MQTT-Broker, Home Assistant und ESPHome-Dashboard erreicht. Nur das Bauen des
  Container-Images lädt einmalig aus dem Netz.
- `tesvor-map` schreibt die Karte als Dateien in den `www`-Ordner von Home Assistant. Das ist keine
  Netzwerkverbindung und fehlt deshalb im Bild, ebenso die UART-Leitung zur Hauptplatine.
- Liegt der Roboter in einem eigenen WLAN oder VLAN, müssen 6053 und 3232 zum Roboter sowie 1883 vom
  Roboter zum Broker erlaubt sein. Die automatische Erkennung (mDNS) geht meist nicht über Netzgrenzen,
  dann den Roboter in ESPHome und Home Assistant mit fester IP eintragen.

## An das eigene Netz anpassen

Das Bild stammt aus [NetPort Doku](https://github.com/joschnurr/NetPort-Doku). Die Datei
[`netzwerk.netport.json`](netzwerk.netport.json) herunterladen, unter
<https://joschnurr.github.io/NetPort-Doku/> mit „Öffnen“ laden und eigene Adressen eintragen. Das
Programm läuft nur im Browser und überträgt keine Daten. Die ausgefüllte Datei zeigt den Aufbau des
eigenen Netzes und gehört nicht in ein öffentliches Repository.
