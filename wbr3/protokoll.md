# Tesvor X500 mit WBR3-Modul: Protokoll und Firmware-Analyse

> Verfasst von [user98258](https://github.com/user98258), mit Erlaubnis unter der MIT-Lizenz übernommen
> ([Issue #1](https://github.com/joschnurr/tesvor-x500-homeassistant/issues/1)). Die Angaben beruhen auf
> seinem Gerät und sind im Repository nicht nachgeprüft. Abweichend von Abschnitt 1 und 9 nutzt die
> Firmware in `wbr3/esphome/` nicht die ESPHome-Komponente `tuya:`, sondern bildet das Modul selbst nach.

Analyse von `wbr3-image.bin` (2 MiB Flash-Abbild), abgeglichen mit Mitschnitten vom Roboterbetrieb.

Vertrauensstufen:

- **sicher**: direkt aus Firmware oder Logs belegt.
- **wahrscheinlich**: aus Firmware-Struktur oder Tuya-Standard abgeleitet, passt zu den Logs.
- **Vermutung**: plausibel, aber nicht überprüft.

---

## 1. Kurzfassung

- Das WBR3 ist ein **Tuya-Modul mit Realtek RTL8720CF** (Cortex-M33, WLAN + BLE).
- Die Firmware ist Tuyas generische **„Common UART“-Firmware** (Version 2.5.2). Sie enthält keine roboterspezifische Logik. Das Modul reicht Datenpunkte (DPs) zwischen Roboter-MCU und Tuya-Cloud durch. Die Bedeutung der DPs steht im Cloud-Schema, nicht im Modul.
- Die Hauptplatine spricht das **Tuya-MCU-Protokoll** (`55 AA …`) mit **115200 Baud, 8N1**.
- Das Modul hat einen **Flow-Dienst für Kartendaten**. Die Hauptplatine streamt die Karte erst, wenn das Modul **Netzstatus „mit Cloud verbunden“ (0x04)** meldet.
- **Folge für ESPHome:** Ein ESP muss das Modul nachbilden, also Heartbeat, Produktinfo, Arbeitsmodus und Netzstatus beantworten. Die ESPHome-Komponente `tuya:` übernimmt das.

---

## 2. Flash-Aufteilung

Die Partitionstabelle (AmebaZ2-Format) ist unverschlüsselt. Geparst mit `ltchiptool`.

| Bereich (Offset) | Größe | Inhalt |
|---|---|---|
| `0x000000` | | Partitionstabelle: Boot, FW1, FW2, 256 Byte User-Data |
| `0x001000` | 4 KiB | Realtek-System-Data, fast leer |
| `0x004000` | 32 KiB | Bootloader (Einsprung `0x10038100`) |
| `0x010000` | 900 KiB | **FW1**: Realtek-Werkstest-Firmware (siehe 3.1) |
| `0x0F0000` | 900 KiB | **FW2**: Tuya-Anwendung (siehe 3.2) |
| `0x1D5000` | 12 KiB | KV-Speicher, Swap-Bereich (verschlüsselt) |
| `0x1D8000` | 4 KiB | KV-Speicher, Schlüsselseite (Magic `0x13579753`) |
| `0x1D9000` | 48 KiB | KV-Speicher, Datenseiten (AES-ECB, siehe 4) |
| `0x1E5000` | 108 KiB | UF-Dateisystem (Magic `0x98764321`, siehe 10.13) |

Die Grenzen des KV-Speichers und des UF-Bereichs stehen als Konfigurationstabelle in FW2 (Flash `0x1BE73C`): Datenblöcke à `0x1000`, Swap `0x1D5000`/`0x3000`, Schlüssel `0x1D8000`, UF `0x1E5000`/`0x1B000`.

FW1 und FW2 sind unterschiedlich aufgebaut:

- **FW1:** SRAM-Teil (`0x10000480`) und zwei XIP-Teile (`0x9B000140`, `0x9B800140`).
- **FW2:** ein XIP-Teil (`0x9B000220`, ca. 825 KiB) und ein SRAM-Teil (`0x10000480`).

Beide sind nur signiert (HMAC-SHA256), nicht verschlüsselt (`is_encrypted = 0`, SCE aus). Der Code ist direkt disassemblierbar.

Adressumrechnung FW2:

- XIP: `Flash = virt − 0x9B000000 + 0x0F0000`
- SRAM: `Flash = virt − 0x10000480 + 0x1BE5C0`

---

## 3. Firmware-Inhalte

### 3.1 FW1: Realtek-Werkstest-Firmware

- Enthält den Realtek-AT-Befehlssatz (Liste in 10.10). Läuft in der Fabrik für HF-Kalibrierung und Tests. Für den Roboterbetrieb irrelevant.
- Mit `ATSC`/`ATSR` ließe sich theoretisch zwischen FW1 und FW2 umschalten. **Nicht ausprobieren**, solange kein Backup-Weg getestet ist.

### 3.2 FW2: Tuya-„Common UART“-Firmware

| Merkmal | Wert |
|---|---|
| Plattform | `rtl8720cf_ameba` |
| Firmware-Version (`swv`) | 2.5.2 |
| Firmware-Key (`firmk`) | vorhanden (nicht dokumentiert) |
| Produkt-Key (`pk`, vom MCU) | vorhanden (nicht dokumentiert) |
| MCU-Firmware-Version (`dev_swv`) | 1.3.3 |
| Protokollversionen | `pv` 2.2, `lpv` 3.3 (LAN), `bv` 40.00 (Baseline) |
| Weitere Komponenten | `cadv` 1.0.3, `cdv` 1.0.0, IR-Komponente 1.0.7 |
| RTOS | FreeRTOS v10.0.1 (heap_5) |

Komponenten:

| Komponente | Zweck | Relevanz für den Roboter |
|---|---|---|
| `ty_uart_public_protocol` | Rahmenaufbau, RX/TX, Wiederholungen | **Kern** |
| `ty_uart_common_service` | Heartbeat, Produktinfo, DP-Weiterleitung, Netzstatus | **Kern** |
| `ty_uart_public_auto_baud` | Baudraten-Erkennung, speichert `baud_cfg` | ja |
| `ty_uart_public_flow_service` | **Streaming für Saugroboter-Karten** | ja, Karte |
| `…down_load` / `…file_service` | MCU-OTA und Dateidownload zum MCU | nein |
| `ty_uart_public_weather_service` | Wetterdaten an MCU | nein |
| `ty_uart_ir_service` | Infrarot | nein |
| `ty_uart_public_ffc_ble` | BLE-Fernbedienungs-Kopplung | nein |
| `svc_mf_test` | Produktionstest | nein |

---

## 4. Gespeicherte Konfiguration (KV-Speicher)

Der KV-Speicher ist mit dem bekannten Tuya-Schema verschlüsselt. `bk7231tools` (`KVStorage.find_storage`) entschlüsselt ihn auch für RTL8720CF.

| Schlüssel | Inhalt | Bemerkung |
|---|---|---|
| `baud_cfg` | `{"baud":115200}` | automatisch erkannte UART-Baudrate |
| `gw_di` | Firmware-/Produktversion, Firmware-Key, `dtp 9`, keine devId | Geräteinfo |
| `gw_bi` | UUID, Auth-Key, PSK, Fabrik-PIN, `ap_ssid "SmartLife"`, `country_code "CN"`, `prod_test false` | Werkszugangsdaten, **nicht veröffentlichen** |
| `gw_wsm` | alle WLAN-Felder `null`, `nc_tp 1`, `stat 1` | keine WLAN-Daten gespeichert |
| `gw_ai` | alle Felder `null` | nicht aktiviert |
| `wf_start_md` | 129 | Start-/Kopplungsmodus |

Folgerungen:

- Das **DP-Schema ist nicht gespeichert**. Die DP-Bedeutungen stammen aus Beobachtung (Abschnitt 7).
- Der Produkt-Key kommt von der Hauptplatine (Antwort auf Befehl `0x01`).

---

## 5. UART-Protokoll (Tuya MCU Serial Protocol)

### 5.1 Physikalisch

- 115200 Baud, 8N1, keine Flusskontrolle.
- Das Originalmodul stellt die Baudrate selbst ein (`ty_uart_auto_baud` testet Raten, bis eine gültige Antwort kommt).

### 5.2 Rahmenaufbau

```text
55 AA  VER  CMD  LEN_H LEN_L  DATA[LEN]  CHK
```

| Feld | Bedeutung |
|---|---|
| `55 AA` | Header |
| `VER` | `0x00` = Modul → MCU, `0x03` = MCU → Modul |
| `CMD` | Befehl (Tabelle 5.4) |
| `LEN` | Datenlänge, Big-Endian |
| `CHK` | Summe aller vorherigen Bytes inkl. Header, modulo 256 |

Beispiel (Akku 98 %):

```text
55 AA 03 07 00 08 | 06 02 00 04 00 00 00 62 | 7F
                    DP 6, Typ 2 (Zahl), Länge 4, Wert 0x62 = 98
```

### 5.3 Datenpunkt-Format (in 0x06, 0x07, 0x22)

```text
DPID  TYP  LEN_H LEN_L  WERT[LEN]
```

Mehrere DPs dürfen in einem Rahmen hintereinander stehen.

| Typ | Name | Länge |
|---|---|---|
| `0x00` | raw | variabel |
| `0x01` | bool | 1 |
| `0x02` | value (int32, Big-Endian) | 4 |
| `0x03` | string | variabel |
| `0x04` | enum | 1 |
| `0x05` | bitmap | 1/2/4 |

Die Firmware prüft Typ und Wertebereich gegen das Schema. Ohne Cloud-Schema greift diese Prüfung nicht.

### 5.4 Befehlstabelle

Die Tabelle liegt in FW2 (Flash `0x1BECB8`, Einträge `{cmd, handler, n, sub}`). Namen stammen aus den Log-Strings der Handler. Alle Sendeaufrufe im UART-Code wurden nach Befehlskonstanten durchsucht, die Tabelle sollte also vollständig sein.

- **Handler** = das Modul verarbeitet den Befehl, wenn er vom MCU kommt.
- **kein Handler** = nur vom Modul gesendet oder ungenutzt.

| CMD | Richtung | Funktion | Bedeutung | Stand |
|---|---|---|---|---|
| `0x00` | M→MCU, Antwort MCU→M | `recv_jump_pack` | **Heartbeat.** Modul sendet `55 AA 00 00 00 00 FF`, MCU antwortet `55 AA 03 00 00 01 00 03` (erstes Mal) bzw. `… 01 01 04`. Kommt später erneut `00`, wertet das Modul das als MCU-Neustart und sendet sofort Netzstatus `0x03` und „alle DPs abfragen“ `0x08` | sicher |
| `0x01` | M→MCU, Antwort JSON | `recv_prod_info` | **Produktinfo** (5.8) | sicher |
| `0x02` | M→MCU, Antwort | `recv_work_mode` | **Arbeitsmodus**: leer = MCU steuert LED/Taste selbst; 2 Byte = GPIO für Status-LED und Reset-Taste; 3 Byte = zusätzlich BLE-LED-GPIO. Konflikte (`same IO!`, `IO conflict!`) lehnt die Firmware ab | sicher |
| `0x03` | M→MCU | (kein Handler) | **WLAN-Status melden** (5.6) | Tuya-Standard |
| `0x04` | MCU→M | Handler, Antwort `0x04`, dann Reset | MCU verlangt WLAN-Reset/Neukopplung | sicher |
| `0x05` | MCU→M | Handler, Antwort `0x05` | WLAN-Reset mit Moduswahl (0 = Smartconfig, 1 = AP) | sicher |
| `0x06` | M→MCU | (kein Handler) | **DP setzen** (Befehl aus App/Cloud) | Tuya-Standard |
| `0x07` | MCU→M | `data_upload_async_proc` | **DP melden** (Status) | sicher |
| `0x08` | M→MCU | (kein Handler) | **alle DPs abfragen**, MCU antwortet mit `0x07` | Tuya-Standard |
| `0x0A` | M→MCU, Antwort MCU→M | `upgrade_start_recv` | MCU-OTA: Start/Paketgröße (10.3) | sicher |
| `0x0B` | M→MCU, Antwort MCU→M | `upgrade_confirm_recv` | MCU-OTA: Datenpaket/Quittung | sicher |
| `0x0C` | MCU→M | Handler, Antwort 7 Byte | GMT-Zeit abfragen (10.2) | sicher |
| `0x0E` | MCU→M | `recv_func_test` | WLAN-Funktionstest (5.9) | sicher |
| `0x0F` | MCU→M | Handler, 4 Byte BE | freier Speicher des Moduls | sicher |
| `0x1C` | MCU→M | `recv_local_datetime` | Ortszeit abfragen (10.2) | sicher |
| `0x20` | MCU→M | `recv_weather_open` | Wetterdienst öffnen (10.4) | sicher |
| `0x21` | M→MCU | (kein Handler) | Wetterdaten senden | Tuya-Standard |
| `0x22` | MCU→M | `data_upload_sync_proc` | DP melden **synchron** (Quittung `0x23`) | sicher |
| `0x23` | M→MCU | (kein Handler) | Ergebnis von `0x22` | Tuya-Standard |
| `0x24` | MCU→M | Handler, Antwort 1 Byte | WLAN-RSSI (dBm, vorzeichenbehaftet), `00` = nicht verbunden | sicher |
| `0x25` | MCU→M | Handler | Heartbeat abschalten | sicher |
| `0x26` | MCU→M | `recv_connect_flow` | **Karten-Streaming**: Dienst öffnen | sicher |
| `0x27` | MCU→M | `flow_data_start` | Karten-Streaming: Start | sicher |
| `0x28` | MCU→M | `flow_data_trans` | Karten-Streaming: Datenpaket | sicher |
| `0x29` | MCU→M | `flow_data_end` | Karten-Streaming: Ende | sicher |
| `0x2A` | MCU→M | `recv_uart_wf_net` | WLAN-Daten seriell übergeben: `{"s":"SSID","p":"Passwort","t":"Token"}`, Token 14 Zeichen. Antwort: `00` ok, `01` nicht im Kopplungsmodus, `02` ungültig, `03` kein Speicher | sicher |
| `0x2B` | MCU→M | `upload_net_state_tomcu` | Netzstatus abfragen | sicher |
| `0x2C` | MCU→M | `__recv_func_ap_connect_test` | Verbindungstest mit vorgegebenem AP (JSON `ssid`/`password`) | sicher |
| `0x2D` | MCU→M | `recv_func_get_wifi_mac` | MAC-Adresse abfragen | sicher |
| `0x2E` | M→MCU | (kein Handler) | IR-Status | Tuya-Standard |
| `0x2F` | MCU→M | `recv_func_ir_test` | IR-Test | sicher |
| `0x30` | MCU→M | `mul_map_data_trans` | **Multi-Map-Daten** (Versionsbyte muss `0x00` sein) | sicher |
| `0x31` | M→MCU, Antwort MCU→M | `down_file_start_recv` | Dateidownload zum MCU: Start (10.3) | sicher |
| `0x32` | M→MCU, Antwort MCU→M | `down_file_confirm_recv` | Dateidownload: Paket/Quittung | sicher |
| `0x34` | beide | Untertabelle (5.5) | erweiterte Dienste | sicher |
| `0x35` | beide | Untertabelle (5.5) | BLE-Dienste | sicher |

Für den Roboter wichtig sind `0x00`, `0x01`, `0x02`, `0x03`/`0x2B`, `0x06`, `0x07`, `0x08` und für die Karte `0x26`–`0x30`.

### 5.5 Unterbefehle von 0x34 und 0x35

Format: `55 AA VER 34 LEN SUB DATA… CHK`

| CMD/SUB | Funktion | Bedeutung |
|---|---|---|
| `34/01` | `expand_service_open_timer_up_handle` | Zeitbenachrichtigung einschalten; 1 Byte Zeitart (`00` GMT, `01` Ortszeit) |
| `34/02` | (M→MCU) | Zeitbenachrichtigung, 9 Byte: `02 ART JJ MM TT hh mm ss WT` (WT: 1 = Montag … 7 = Sonntag) |
| `34/03` | `expand_service_pull_weather_data` | Wetterdaten anfordern |
| `34/04` | `expand_service_open_reset_up_handle` | Benachrichtigung bei Modul-Reset einschalten |
| `34/05` | Handler | **Modul-Reset-Meldung** M→MCU, `05 GRUND` mit GRUND 0/1/2 (lokal, aus App entfernt, Werksreset; Zuordnung nach Tuya-Doku). Wird im 1-s-Takt wiederholt, bis der MCU mit `34/05` quittiert |
| `34/06` | `get_id_map_data_trans` | **Karten-Session-ID holen** |
| `34/08` | `expand_service_open_wifi_debug_handle` | WLAN-Debug-Level setzen |
| `35/01` | `ble_scan_test_func` | BLE-Scan-Test (nur mit Cloud-Zugangsdaten) |
| `35/02` | `ble_ffc_open_func` | BLE-FFC öffnen |
| `35/03` | (M→MCU) | BLE-FFC-Ereignis |

### 5.6 Netzstatus (0x03 vom Modul, 0x2B auf Anfrage)

| Wert | Bedeutung |
|---|---|
| `0x00` | Smartconfig-Kopplung |
| `0x01` | AP-Kopplung |
| `0x02` | WLAN konfiguriert, nicht verbunden |
| `0x03` | mit Router verbunden |
| `0x04` | **mit Cloud verbunden** |
| `0x05` | Low-Power |
| `0x06` | Smartconfig + AP gleichzeitig |

Ein Ersatzmodul sollte nach dem Handshake `0x04` melden. Viele MCUs schalten erst dann Funktionen frei, etwa Karten-Streaming oder regelmäßige Meldungen.

### 5.7 Startablauf

```text
Modul → 55 AA 00 00 00 00 FF                 Heartbeat (anfangs alle 3 s, dann 15 s)
MCU   → 55 AA 03 00 00 01 00 03              erste Antwort (00 = MCU frisch gestartet)
Modul → 55 AA 00 01 00 00 00                 Produktinfo?
MCU   → 55 AA 03 01 LL LL {JSON} CHK         z. B. {"p":"<Produkt-Key>","v":"1.3.3",…}
Modul → 55 AA 00 02 00 00 01                 Arbeitsmodus?
MCU   → 55 AA 03 02 00 00 04                 (oder mit 2–3 Byte GPIO-Angaben)
Modul → 55 AA 00 03 00 01 04 07              Netzstatus = mit Cloud verbunden
MCU   → 55 AA 03 03 00 00 05                 Quittung
Modul → 55 AA 00 08 00 00 07                 alle DPs abfragen
MCU   → 55 AA 03 07 …                        Status aller DPs
```

**MCU-Neustart im Betrieb:** Antwortet der MCU auf einen späteren Heartbeat wieder mit `00`, sendet das Original-Modul sofort Netzstatus `0x03` und `0x08`. Ein Ersatz-ESP sollte das genauso machen. Sonst fehlen nach einem Roboter-Neustart Netzstatus `0x04` und damit das Karten-Streaming.

### 5.8 Produktinfo (Antwort auf 0x01), JSON-Felder

| Feld | Bedeutung | Bemerkung |
|---|---|---|
| `p` | Produkt-Key | Pflicht |
| `v` | MCU-Firmware-Version | beim X500 `1.3.3` |
| `m` | Kopplungsmodus/Fähigkeiten | 0/1/2 nach Tuya-Doku |
| `n` | Netz-Fähigkeit | optional |
| `mt` | Timeout für MCU-OTA in Sekunden | |
| `ir` | IR-Pins `"tx.rx"` | aktiviert IR-Dienst, beim Roboter nicht zu erwarten |
| `low` | Low-Power-Modus | 0/1 |

### 5.9 WLAN-Funktionstest (0x0E)

Der MCU sendet `55 AA 03 0E 00 00 10`. Das Modul sucht die SSID `tuya_mdev_test` und antwortet mit 2 Byte:

| Antwort | Bedeutung |
|---|---|
| `00 01` | nicht autorisiert (keine UUID/Auth-Key) |
| `00 00` | SSID nicht gefunden |
| `01 RR` | gefunden, `RR` = Signalstärke 0–100 |

Ein Ersatz-ESP kann z. B. `55 AA 00 0E 00 02 01 64 74` antworten (gefunden, 100 %).

### 5.10 Karten-Streaming (0x26–0x30): Verhalten des Moduls

- Das Modul **parst die Kartendaten nicht**. Es reicht die Nutzdaten unverändert an einen MQTT-Puffer weiter und setzt einen 6-Byte-Kopf davor. Das Kartenformat legt allein die Roboter-Firmware fest.
- Jeder Befehl wird mit demselben Code und 1 Status-Byte beantwortet:

| MCU sendet | Modul antwortet | Status |
|---|---|---|
| `0x26` (Dienst öffnen) | `0x26` + `00` | immer `00`, wenn Flow-Dienst aktiv |
| `0x27` (Start) | `0x27` + Status | `00` ok, `03` Fehler (z. B. < 10 KiB freier RAM) |
| `0x28` (Daten) | `0x28` + Status | `00` ok, `03` Fehler, `04` Länge ungültig |
| `0x29` (Ende) | `0x29` + Status | `00` ok, `03` Fehler |

- Bei `0x28` müssen die Daten **6 bis 1038 Byte** lang sein: 2 Byte Stream-ID, 4 Byte Offset, danach bis 1032 Byte Daten.
- Gesendet wird nur bei Netzstatus `0x04`. Sonst antwortet das Modul mit Status `03`. Ein Ersatz-ESP sollte daher immer `00` antworten und die Daten selbst speichern.

### 5.11 Kartenformat (beobachtet)

**Ablauf:**

- Der Roboter schickt Kartendaten erst nach Netzstatus `0x04`. Ohne Handshake kam nie ein Kartenpaket.
- `0x26` und `0x34/06` schickt der X500 **nicht**. Er beginnt direkt mit `0x27`.
- Beim Start einer Reinigung beendet der Roboter zuerst den Stream der vorigen Fahrt (`0x29`), dann beginnt er einen neuen (`0x27`). Am Ende der Fahrt (Andocken) kommt **kein** `0x29`. Der Stream bleibt offen bis zur nächsten Reinigung.
- `0x29` wird oft zweimal im Abstand von etwa 100–200 ms gesendet. Die Wiederholung ist harmlos.

**Befehle:**

| Befehl | Nutzdaten | Bedeutung |
|---|---|---|
| `0x27` | `ID_H ID_L` | neuer Kartenstream, 16-Bit-Stream-ID (vom Roboter hochgezählt) |
| `0x28` | `ID_H ID_L` `N3 N2 N1 N0` `Punkte…` | Kartenpaket: Stream-ID, 32-Bit-**Paketnummer** (0, 1, 2 …, Big-Endian), danach Punkte |
| `0x29` | `ID_H ID_L` `N3 N2 N1 N0` | Stream beendet. Die 4 Byte sind die **Anzahl der Pakete** (letzte Paketnummer + 1) |

**Punkte:** je 3 Byte, 1–12 Punkte pro Paket (Mittel etwa 6), ein Paket etwa alle 2 s:

```text
X  Y  TYP      X, Y: Rasterkoordinaten (unsigned), Startpunkt der Fahrt = (128, 128)
```

| Typ | Häufigkeit | Bedeutung | Begründung |
|---|---|---|---|
| `0` | sehr häufig | **aktuelle Roboterposition** | immer erster Punkt eines Pakets; springt pro Paket um 0–4 Zellen |
| `1` | häufig | **Hindernis / Wand** | liegt 1–2 Zellen neben der Position (Stoß-/Seitensensoren), bildet geschlossene Raumumrisse |
| `2` | am häufigsten | **gereinigte Fläche** | die Zelle unter dem Roboter wird fast immer im selben Paket als Typ 2 gemeldet |
| `3` | einmal pro Fahrt | **Roboter auf der Ladestation** | letzter Positionspunkt nach dem Andocken (DP 5 = 5) |

Weitere Eigenschaften:

- Die Pakete sind **inkrementell**: Eine Zelle kann mehrfach gemeldet werden, gültig ist der zuletzt gemeldete Typ. Zellen wechseln häufig zwischen 1 und 2.
- **Zellgröße etwa 20 cm** (0,04 m² pro Zelle). DP 16 ist bei allen Fahrten exakt **0,40 × Anzahl der Typ-2-Zellen**, also die gereinigte Fläche in 0,1 m².
- Die Karte ist so oder so gespiegelt. Ob die y-Achse nach oben oder unten wächst, ist offen.

Die ESP-Firmware veröffentlicht die Rohdaten unverändert auf MQTT (`${topic_prefix}/map/raw`, JSON mit `cmd`, `len`, `hex`). Zum Zeichnen werden Stream-ID und Paketnummer (6 Byte) abgezogen und der Rest in 3-Byte-Punkte zerlegt. Das erledigt der Ordner `wbr3/tesvor-map/` (Python-Writer plus HTML-Ansicht mit Zeit-Slider für Home Assistant).

---

## 5a. Produktionstest-Modus des Moduls

Die Firmware enthält Tuyas Werkstest (`svc_mf_test`). Er ist vom MCU-Protokoll getrennt:

- Beim Start öffnet das Modul den UART kurz mit **9600 Baud** und wartet auf Testrahmen (Header `55 AA`, Summen-Prüfsumme). Kommt nichts, läuft die normale Firmware weiter.
- Er ist nur bis 15 Minuten nach der Aktivierung erreichbar. Das Modul hier ist nicht aktiviert, der Modus wäre also erreichbar.
- Befehlscodes: `0x00`–`0x03`, `0x06`–`0x13`, `0x1C`, `0xF0` (Zuordnung siehe 10.7).
- Funktionen laut Antwort-Strings: Zugangsdaten lesen und schreiben, MAC, Ländercode (`US`, `JP`, `JP1`, `EU`, `CN`), WLAN-Test, BLE-Scan, Firmware-Info, GPIO-Test, KV-Werte mit CRC32, UART-Firmware-Update, Reset.
- Praktischer Nutzen für den Roboter: gering.

---

## 6. Abgleich mit den Logs

- Alle Rahmen in den Logs haben eine korrekte Tuya-Prüfsumme. Baudrate und Bitreihenfolge stimmen.
- Es gibt **keine Antworten des ESP** in den Logs. Der Roboter meldet trotzdem DP-Änderungen per `0x07`. Er funktioniert also ohne Handshake, aber eingeschränkt: Er meldet nur Änderungen und streamt keine Karte. Für volle Funktionalität muss das Modul die Cloud-Anbindung vortäuschen.


---

## 7. Datenpunkte des Tesvor X500

Das Schema ist nicht im Modul gespeichert. Die Tabelle stammt aus Mitschnitten. Namen orientieren sich am Tuya-Schema für Saugroboter.

Spalte „0x08“: DP kam in der Antwort auf „alle DPs abfragen“ (Roboter voll auf der Station). Fehlt er, sendet der Roboter ihn nur bei Ereignissen oder er ist ein reiner Befehls-DP.

| DP | Typ | 0x08 | Werte | Bedeutung | Stand |
|---|---|---|---|---|---|
| 1 | bool | ja | 0/1 | **Wach/Standby** (`power`) | sicher |
| 2 | bool | ja | 0/1 | **Start/Pause** (`power_go`): 1 = Start/Fortsetzen, 0 = Pause | sicher |
| 3 | enum | nein | 0–5 | **Reinigungsmodus** (`mode`), siehe unten | sicher |
| 4 | enum | ja | 0–4 | **Handsteuerung** (`direction_control`), siehe unten | sicher |
| 5 | enum | ja | 0–7 | **Zustand** (`status`), siehe unten; Reihenfolge weicht vom Tuya-Standard ab | sicher |
| 6 | value | ja | 0–100 | **Akku in %** (`electricity_left`), nur bei Änderung | sicher |
| 13 | – | – | – | „Roboter suchen“ nach Tuya-Standard: **nicht vorhanden** | sicher |
| 14 | enum | ja | 0–4 | **Saugstärke** (`suction`), siehe unten | sicher |
| 15 | string (11 Zeichen) | nein | `MMMAAAKKKKK` | **Reinigungsprotokoll** der vorigen Fahrt, siehe unten | wahrscheinlich |
| 16 | value | ja | 0…128 | **gereinigte Fläche** in 0,1 m²; exakt 0,4 × Typ-2-Zellen, nie sinkend. Bei Kantenreinigung immer 0 | wahrscheinlich |
| 17 | value | ja | 0…26+ | **Reinigungsdauer in Minuten**, alle 30 s, bleibt nach der Fahrt stehen | sicher |
| 18 | bitmap (2 Byte) | ja | 0, 2 | **Fehler-Bitmap**, siehe unten; `0x0002` = Kantenbürste blockiert | sicher |
| 19 | raw (3 Byte) | ja | `01 00 F0` | unbekannt (Zeitplan, Nicht-stören oder Verbrauchsteile?) | offen |
| 101 (`0x65`) | enum | ja | 0 | herstellereigen; Bedeutung unklar, kam einmal nach einer Wischfahrt | offen |
| 102 (`0x66`) | bool | ja | 0/1 | herstellereigen: **Töne und Sprachansagen an/aus**. Bei 0 bleibt der Roboter stumm; Rückmeldung kommt als enum **und** bool | sicher |
| 130 (`0x82`) | value | ja | = DP 6 | herstellereigene Akku-Kopie | sicher |

Beispiele:

```text
Play gedrückt:     DP2=0  DP1=1  DP5=0
Reinigung Start:   DP5=1  DP3=1  DP2=1  DP14=1
Dock/Laden Start:  DP5=5  DP3=0  DP2=0
Voll auf Station:  DP2=0  DP1=0  DP5=0
```

Steuerbefehl (Befehl `0x06`), z. B. Start: `55 AA 00 06 00 05 02 01 00 01 01 0F` (DP 2 = true). Der Roboter bestätigt jeden gesetzten DP mit `0x07`.

### Werte der Steuer-DPs

**DP 3, Reinigungsmodus** (Setzen startet den Modus sofort, mit Sprachansage):

| Wert | Wirkung |
|---|---|
| 0 | „kein Modus“, wird nach Andocken oder Handsteuerung gemeldet |
| 1 | „Intelligenter Reinigungsmodus“ (normal) |
| 2 | „an den Wänden“ (Kantenreinigung) |
| 3 | **Wischen**. Der Roboter wählt es selbst, wenn er mit Wischaufsatz per Start losfährt. Ohne Aufsatz ohne Wirkung |
| 4 | „Zentraler Reinigungsmodus“ (Spot). Setzt Saugstärke auf Maximal, endet nach etwa einer Minute selbst |
| 5 | „Aufladung“: Fahrt zur Station |

Beobachtungen zu Modus 5:

- Nach dem Absetzen auf den Boden sucht der Roboter die Station erneut.
- Auch auf der Station wacht er nach einer Heimfahrt von selbst auf und dockt neu an, ohne dass das Modul etwas sendet. Vermutlich prüft er den Ladekontakt und dockt neu an, wenn kein Ladestrom fließt.
- Standby (DP 1 = 0) oder Stopp (DP 2 = 0) auf der Station ändern daran nichts. Es gibt keinen DP, der das abschaltet.

**DP 4, Handsteuerung:**

| Wert | Wirkung |
|---|---|
| 0 | vorwärts, **bis Stopp kommt** |
| 1 | um 180° drehen (per DP nicht als Rückwärtsfahrt auslösbar) |
| 2 | links drehen (gegen den Uhrzeigersinn), bis Stopp |
| 3 | rechts drehen (im Uhrzeigersinn), bis Stopp |
| 4 (und größer) | Stopp; der Sauger läuft dabei kurz an |

Bei Handsteuerung meldet der Roboter `DP 5 = 7` und `DP 3 = 0`. Nach der Bewegung fallen DP 4, DP 2 und DP 5 auf 0 zurück.

**DP 5, Zustand** (weicht vom Tuya-Standard ab, dort 2 = Kante, 3 = Spot, 6 = voll):

| Wert | Zustand | Beleg |
|---|---|---|
| 0 | Standby (auch voll geladen auf Station, nach Pause, nach Spot-Ende) | Logs |
| 1 | reinigt (Smart, DP 3 = 1) | Logs |
| 2 | **Wischen** (DP 3 = 3) | Log |
| 3 | **Kantenreinigung** (DP 3 = 2) | Log |
| 4 | **Rückfahrt zur Station** | Logs |
| 5 | lädt | Logs |
| 6 | **Spot-Reinigung** (DP 3 = 4) | Logs |
| 7 | **Handsteuerung** | Test |

Beim Start meldet der Roboter oft kurz `DP 5 = 0`, etwa 200 ms vor dem eigentlichen Zustand.

**DP 14, Saugstärke** (jede Änderung wird mit einem Piepton bestätigt):

| Wert | Wirkung |
|---|---|
| 0 | Maximal („super“) |
| 1 | Normal (Standard beim Start) |
| 2 | klingt wie 1 (vielleicht „Auto“ oder „Leise“) |
| 3 | Stark |
| 4 | **aus**: wird auf der Station und mit Wischaufsatz gemeldet; Senden hat keine Wirkung |

**DP 18, Fehler** (2-Byte-Bitmap):

| Bit | Wert | Fehler |
|---|---|---|
| 1 | `0x0002` | Kantenbürste blockiert |

Andere Bits sind bisher nicht beobachtet. Die Bit-Belegung des Tuya-Standards passt nicht sicher, deshalb steht hier nur, was getestet ist.

**Wischmodus:**

- Die Fläche (DP 16) und Zeit (DP 17) zählen wie bei der Smart-Reinigung. Die Karte sieht genauso aus (Typ 0/1/2).
- Den Wischmodus wählt der Roboter selbst, wenn der Aufsatz erkannt wird und nur „Start“ gesendet wird.
- Der Roboter sendet `0x27` für einen Stream zweimal, wie bei `0x29`.

**Kantenreinigung:** DP 5 = 3, DP 14 = 1. Sie endet nur durch DP 2 = 0 (kein eigenes Ende). DP 16 bleibt 0, DP 17 zählt normal.

**DP 15, Reinigungsprotokoll:** 11 Ziffern als String, `MMM AAA KKKKK`:

| Stellen | Bedeutung | Beispiel `00100100011` |
|---|---|---|
| 1–3 | Dauer in Minuten | `001` = 1 min |
| 4–6 | Fläche in m², abgerundet | `001` = 1 m² |
| 7–11 | Stream-ID der Fahrt (aus `0x27`/`0x29`) | `00011` = Stream 11 |

Der Roboter sendet es beim **Start der nächsten** Reinigung, direkt vor dem `0x29` des alten Streams. Bisher kam es nur nach selbst beendeten Fahrten (fertig oder Fehler), nicht nach Fahrten, die von Hand gestoppt wurden, und nicht bei Fläche 0. Die Bedingung ist noch nicht sicher.

**Standby bei vollem Akku:** Auf der Station meldet der Roboter `DP 1 = 0`, `DP 2 = 0`, `DP 5 = 0`, nicht Zustand 6.

### Noch offen

- DP 18: weitere Fehlerbits (Rad blockiert, Hauptbürste, Staubbehälter, Absturzsensor).
- DP 3 = 3 mit montiertem Wischaufsatz direkt senden.
- DP 101 während einer Reinigung umschalten.
- DP 14 = 2: Unterschied zu 1 über eine längere Fahrt beobachten.
- DP 19 (`01 00 F0`): Bedeutung unbekannt.
- DP 15 nach einer normal beendeten Smart-Reinigung bestätigen.

---

## 8. Sonstige Funde

- **Cloud-Endpunkte:** fest einkodierte Tuya-Server (China-Standard, EU, US) und Fallback-IPs in AWS-Regionen.
- **Kopplungs-AP:** `SmartLife` (offen), Standard-IP im Bereich `192.168.175.0/24`.
- **Ländercode:** `CN` (Werkseinstellung).
- **LAN-Protokoll:** `lpv 3.3` (TCP 6668, AES mit `local_key`). Ohne Cloud-Aktivierung gibt es keinen `local_key`, also nicht nutzbar.
- **Bluetooth:** Realtek-BLE-Stack plus Tuya-BLE-SDK.
- **eFuse:** Der Bereich der Secure-Boot-Schlüssel ist gesperrt. Die Firmware wird nicht mit eFuse-Schlüsseln geprüft (der HMAC-Schlüssel steht in der Partitionstabelle). **Das Modul lässt sich deshalb mit eigener Firmware flashen** (LibreTiny/ESPHome, `generic-rtl8720cf-2mb-992k`). Das ist eine Alternative zum ESP-Umbau.
- **ROM-Dump:** Realtek-Mask-ROM, für das Protokoll nicht relevant.

---

## 8a. Was das Image nicht enthält

- **Roboterfunktionen:** Reinigungslogik, Sprachansagen, Fehlercodes, Testmodus des Roboters und Kartenformat liegen in der Firmware der **Hauptplatine**. Das WBR3 kennt keinen einzigen Roboter-DP.
- **DP-Schema:** wäre nach Cloud-Aktivierung im KV-Speicher abgelegt worden, fehlt hier.

## Test- und Entwicklungsmodus des Roboters
Taste etwa 10 s beim Einschalten (Schalter auf der Seite) gedrückt halten.

Die Sprachansage kommt von der Hauptplatine, das WBR3 hat keinen Lautsprecher. Tuya-MCUs prüfen im Werkstest oft auch das WLAN-Modul. Passende Befehle wären `0x0E` (WLAN-Test), `0x2C` (Verbindungstest), `0x35/01` (BLE-Scan) sowie `0x04`/`0x05` (WLAN-Reset).

---

## 9. Konsequenzen und nächste Schritte

1. **ESPHome mit `tuya:`-Komponente** (UART 115200): beantwortet Heartbeat, Produktinfo und Arbeitsmodus, meldet Netzstatus `0x04`, fragt mit `0x08` alle DPs ab. Damit lässt sich Abschnitt 7 bestätigen und ergänzen.
2. DPs einzeln testen (Start, Stopp, Heimfahrt, Modus, Saugstärke) und Reaktionen dokumentieren.
3. **Karte:** erledigt. Der Roboter streamt nach Netzstatus `0x04`, das Format steht in 5.11.
4. **Testmodus:** UART mitschneiden, während der Test-/Entwicklungsmodus ausgelöst wird (8a).

---

## 10. Weitere Bestandteile

Für den Roboter ohne Cloud nicht relevant, hier der Vollständigkeit halber.

### 10.1 Heartbeat und Wächter

- **Heartbeat:** alle 3 s, bis der MCU antwortet, danach alle 15 s.
- **Wächter:** Jede Heartbeat-Antwort des MCU setzt ihn auf 90 s zurück. Läuft er ab, startet das Modul neu (`guard time out, go to reset!!!`). Das gilt nur, wenn der MCU schon einmal geantwortet hat und weder `0x25` noch ein OTA läuft. Ein Roboter, der 90 s nicht antwortet, löst also einen Modul-Neustart aus.
- Synchrone Sendungen (`0x22`) warten auf Antwort und werden nach Timeout wiederholt. Die Warteschlange fasst begrenzt viele Einträge.
- `0x25` vom MCU schaltet den Heartbeat ab, für Low-Power-Geräte.

### 10.2 Zeitdienste

- `0x0C` liefert GMT, `0x1C` die Ortszeit.
- Antwort `0x0C`: `[ok, JJ, MM, TT, hh, mm, ss]`, 7 Byte. `ok` = 1 bei gültiger Zeit, Jahr als Jahr − 2000.
- Antwort `0x1C`: 8 Byte, zusätzlich Wochentag (1 = Montag).
- `0x34/01` aktiviert die Zeitbenachrichtigung, danach sendet das Modul die Zeit per `0x34/02`.
- Zeitzone und Sommerzeit kommen aus der Cloud. Fester Standard: China (`+08:00`).

### 10.3 MCU-Firmware-Update (0x0A/0x0B) und Dateidownload (0x31/0x32)

**MCU-OTA** (Ablauf nach Tuya-Standard):

1. Modul sendet `0x0A` mit 4 Byte Firmwaregröße.
2. MCU antwortet mit Paketgröße (`0` = 256 B, `1` = 512 B, `2` = 1024 B).
3. Modul sendet Pakete per `0x0B` (4 Byte Offset + Daten), jedes wird quittiert.
4. Leeres Paket mit Offset = Größe beendet die Übertragung.

Der Timeout kommt aus `mt`. Während des Updates leitet das Modul keine DPs weiter.

**Dateidownload** (`0x31`/`0x32`): allgemeiner Weg, um Dateien aus der Cloud zum MCU zu laden, bei Saugrobotern z. B. Sprachpakete. Möglicherweise hat der X500 seine Ansagen so erhalten. Gespeichert sind sie aber auf der Hauptplatine.

### 10.4 Wetterdienst (0x20, 0x21, 0x34/03)

Der MCU öffnet den Dienst mit `0x20` und nennt die gewünschten Wettercodes im L-K-L-V-Format (Länge, Schlüssel, Länge, Wert). Das Modul fragt die Werte aus der Cloud ab und sendet sie per `0x21` zurück. Saugroboter nutzen das nicht.

### 10.5 Infrarot-Dienst (0x2E, 0x2F)

Aktiv nur, wenn der MCU in der Produktinfo `"ir":"tx.rx"` meldet. Funktionen: IR senden, IR lernen (`{"control":"study"}` / `"study_exit"`), Codes an die Cloud melden, IR-Produktionstest (`0x2F`).

### 10.6 Bluetooth (BLE)

- Realtek-BLE-Stack (GATT-Server, SMP mit LE Secure Connections) plus Tuya-BLE-SDK.
- Zweck: Kopplung per Bluetooth, WLAN-Daten per BLE übertragen, Statusmeldung per BLE solange kein WLAN besteht.
- `0x35/01`: BLE-Scan-Test. `0x35/02`/`0x35/03`: BLE-Fernbedienungs-Kopplung (Bind/Unbind mit Timeout).

### 10.7 Produktionstest: Befehlscodes

Grobe Zuordnung aus den Strings in `__mf_cmd_process`. Die Zweige liegen dicht beieinander, Einzelfälle können verschoben sein:

| Code | Funktion (wahrscheinlich) |
|---|---|
| `0x00` | Testmodus betreten, KV-Speicher öffnen |
| `0x01` | MAC schreiben |
| `0x02`, `0x03` | WLAN-Test mit vorgegebener SSID → `{"ret":true,"rssi":N}` |
| `0x06` | Firmware-Info lesen (`firmName`, `firmVer`) |
| `0x07` | Zugangsdaten schreiben (`auzkey`, `uuid`, `pskKey`, `ap_ssid`, `fac_pin` …) |
| `0x08` | Zugangsdaten lesen |
| `0x09` | MAC lesen |
| `0x0A` | Neustart |
| `0x0B` | Datenblock schreiben mit `len`/`crc32` |
| `0x0D` | User-Parameter schreiben (z. B. `baud`) |
| `0x0E` | Firmware über UART laden (`baud`, `size`, `crc32`) |
| `0x0F` | Update-Ergebnis/OTA-Start melden |
| `0x11` | Prüfsumme/Bestätigung für Upload |
| `0x12` | Ländercode setzen (`CN`, `US`, `JP`, `JP1`, `EU`) |
| `0x13` | Ländercode lesen |
| `0x1C` | KV-Vorbelegung (`type`, `key`, `value`) |
| `0xF0` | Produkt-Befehle mit Untercodes `0x26`, `0x27`, `0xC1`, `0xC5` (HID lesen/schreiben, BLE-Test) |

GPIO-Test (`gpio_test.c`): Pin-Paare werden gegeneinander auf High/Low geprüft, Konfiguration als JSON `"G":[…]`.

### 10.8 Cloud-Anbindung (Tuya IoT)

**Kopplung:**

1. Modul öffnet AP, Smartconfig, EZ/Airkiss oder BLE.
2. App übergibt SSID, Passwort und Token.
3. Modul aktiviert sich per `tuya.device.active` und erhält devId, Schlüssel und Regions-URLs.
4. Betrieb danach über MQTT.

**HTTP-APIs** (`tuya.device.*`): `active`, `token.create`, `info.sync`, `dynamic.config.*`, `upgrade.get`, `upgrade.status.update`, `property.save`, `reset`, `timer.get`, `timer.count`, `uuid.pskkey.get`, `public.data.get` (Wetter), `file.get`, `file.notice`.

**MQTT:**

- Themen `smart/device/in/<devId>` (Cloud → Gerät) und `smart/device/out/<devId>` (Gerät → Cloud).
- JSON `{"protocol":N,"t":Zeit,"data":…}`, verschlüsselt mit dem Schlüssel.

| Protokoll | Funktion |
|---|---|
| 5 | DP-Befehl → wird zu UART `0x06` |
| 11 | Gerät zurücksetzen / entkoppeln |
| 15 | Firmware-Update anstoßen |
| 27 | Konfiguration aktualisieren |
| 41 | Sommerzeit-Tabelle |
| 55 | Fern-Logging konfigurieren |
| 100 | allgemeine Befehle |

Kartendaten gehen über eigene MQTT-Publishes (`mqc_mul_map_pub_sync`, `report_flow_data`).

**Fern-Logging:** Die Cloud kann Logs anfordern (`localLog`, `lanLog`, `mqttRLog`). Diagnose-Abfragen: `netMode`, `sigQry`.

### 10.9 LAN-Protokoll (lokal)

- Version `lpv` 3.3: UDP-Discovery (Ports 6666/6667), TCP-Server (6668), AES-Verschlüsselung.
- Discovery-JSON: `{"ip":…,"gwId":…,"productKey":…,"version":…}`.
- AP-Kopplung über UDP und Airkiss-Discovery (WeChat).

### 10.10 FW1: AT-Befehle der Realtek-Werkstest-Firmware

Laufen vermutlich über die Log-UART des Moduls, nicht über die Roboter-UART.

| Befehl | Funktion |
|---|---|
| `ATS?` / `ATS#` / `ATS!` | Hilfe, Systemtest, Debug-Level |
| `ATSC` / `ATSR` | OTA-Signatur löschen / wiederherstellen (Umschalten FW1 ↔ FW2) |
| `ATSD` / `ATSE` | Register lesen / schreiben |
| `ATSG` | GPIO-Test |
| `ATSK` | Secure-Boot-Schlüssel in eFuse schreiben (**irreversibel**) |
| `ATW0`–`ATW7` | SSID, Passwort, WEP-Key, AP-Parameter |
| `ATWA` / `ATWB` | AP bzw. AP+STA starten |
| `ATWC` / `ATWD` | Verbinden / Trennen |
| `ATWS` / `ATWR` / `ATWY` | Scan, RSSI, SNR |
| `ATWI` | Ping-Test |
| `ATWM` | Promiscuous-Modus |
| `ATWO` | OTA-Update über WLAN |
| `ATWP` / `ATXP` | Energiesparmodus |
| `ATWQ` | Simple Config |
| `ATWZ` / `iwpriv` | Treiber-Parameter, MP-Befehle für HF-Kalibrierung |
| `ATM?` / `ATM#` / `ATM2` | MP-Test, UART-Bridge zum BT-Controller, `bt_power`, `gnt_bt` |

### 10.11 Bootloader und Sicherheit

- Der Bootloader (`0x4000`) wählt die Firmware nach gültiger OTA-Signatur und Seriennummer. Beide Images haben dieselbe Seriennummer. Dass FW2 läuft, zeigt der KV-Speicher, den nur diese Firmware schreibt.
- Verschlüsselte Images (`Sub-Image Decrypt`) und SCE-Entschlüsselung sind unterstützt, hier aber **nicht** aktiv.
- Hash-Prüfung per HMAC-SHA256 mit dem Schlüssel aus der Partitionstabelle. Nicht an eFuse gebunden, eigene Firmware ist also möglich (8).
- Der 256-Byte-`user_data`-Block ist unlesbar, vermutlich verschlüsselt. Bedeutung unbekannt.

### 10.12 Lokale Zeitpläne

Zeitpläne aus der App (z. B. „jeden Montag saugen“) liefen beim X500 sehr wahrscheinlich **im WLAN-Modul**:

- Das Modul holt sie aus der Cloud und speichert sie im Flash.
- Zwei Arten: einmalig (Datum und Uhrzeit) und wiederkehrend (Wochentage als Bitmaske). Jeder Eintrag enthält die DPs als JSON.
- Zur Auslösezeit sendet das Modul die DPs per `0x06` an den MCU. Voraussetzung: gültige Uhrzeit.
- Im Image sind keine Zeitpläne gespeichert (Modul zurückgesetzt).

**Folge:** Ein Ersatz-ESP muss Zeitpläne selbst übernehmen, z. B. als Home-Assistant-Automation, die DP 2 = 1 bzw. DP 3 = 1 setzt.

### 10.13 Flash-Speicher: KV-Speicher und UF-Dateisystem

- **KV-Speicher:** Schlüssel-Wert-Datenbank mit Swap-Bereich, der beim Umschreiben eine Kopie des Blocks aufnimmt. Verschlüsselt.
- **UF-Dateisystem:** kleine unverschlüsselte Dateien. Im Image nur `log_seq_stat`, ein Zähler für Fern-Logging. Für den Roboter ohne Bedeutung.
- Das DP-Schema (`wd_dev_schema_*`) würde hier abgelegt, fehlt aber.

### 10.14 Weitere Bausteine ohne Bedeutung für den Roboter

- **Status-LED und Reset-Taste am Modul:** nur aktiv, wenn der MCU GPIOs in `0x02` angibt. Langes Drücken wird als WLAN-Reset gewertet.
- **Health-Monitor** (`tuya_devos_health`): interne Zustandsüberwachung, nicht untersucht.
- **Airkiss / WeChat:** Kopplungsweg über WeChat.

### 10.15 Noch ungeklärt

- 4 Byte bei Flash `0x1FC000`, Bedeutung unbekannt.
- Genaue Byte-Layouts der OTA- und Wetterantworten sowie von `0x1C`: nach Tuya-Standard angegeben, nicht Byte für Byte nachvollzogen.
- Bedeutung der drei Reset-Gründe in `0x34/05` nur nach Tuya-Doku zugeordnet.
- Zuordnung der Produktionstest-Codes nur grob (10.7).

---

## Anhang: Werkzeuge und Vorgehen

- `ltchiptool` (Partitionstabelle, Firmware-Header)
- `bk7231tools` (KV-Speicher entschlüsseln)
- `capstone` (Thumb-2-Disassembler): Befehlstabelle, Handler über Log-Strings benannt, Sendeaufrufe im UART-Code nach Befehlskonstanten durchsucht
- Flash-Konfiguration von KV-Speicher und UF-Dateisystem: Tabelle bei Flash `0x1BE73C`
- Logauswertung: alle Rahmen als Tuya-Rahmen geparst, Prüfsummen kontrolliert
