#!/usr/bin/env python3
"""Karten-Writer für den Tesvor X500 mit WBR3-Ersatzfirmware (wbr3/esphome/tesvor-x500-wbr3.yaml).

Beitrag von user98258 (GitHub), MIT-Lizenz, siehe Issue #1 des Repositorys.

Die ESPHome-Firmware reicht die Kartenpakete des Roboters unverändert per MQTT weiter
(Format: wbr3/protokoll.md):

  <präfix>/map/raw   {"cmd":"start","hex":"00 11 "}               0x27: neue Fahrt, Stream-ID
                     {"cmd":"data","len":N,"hex":"0011000001DE…"}  0x28: ID, Paketnummer, Punkte (x, y, Typ)
                     {"cmd":"end","hex":"00 11 00 00 01 E0 "}      0x29: Stream zu Ende, Anzahl Pakete
  <präfix>/dp/<nr>   Datenpunkte als Text (5 Zustand, 6 Akku, 16 Fläche, 17 Dauer, 15 Protokoll, …)

Daraus entstehen JSON-Dateien, die die Kartenseite (map.html) abfragt:

  <TESVOR_MAP_DIR>/index.json         Liste aller Fahrten, neueste zuerst
  <TESVOR_MAP_DIR>/runs/<start>_s<id>.json
        packets: [[t_ms, paketnummer, [x, y, typ, x, y, typ, …]], …]   t_ms = ms seit Fahrtbeginn
        events:  [[t_ms, "status"|"battery"|"area"|"clean_time"|"mode"|"suction"|"fault", wert], …]
  <TESVOR_MAP_DIR>/map.html           einmalig von Hand aus app/map.html dorthin kopieren

Die Zeit eines Pakets ist die Empfangszeit beim Writer (das Paket selbst trägt keine Zeit).

Aufrufe:
  python3 tesvor_map_writer.py                         MQTT-Betrieb (Einstellungen über Umgebung)
  python3 tesvor_map_writer.py --import-log LOG [...]  ESPHome-Log(s) mit "<<< 55 AA …"-Zeilen
                                                       einlesen, z. B. zum Testen oder für alte Fahrten
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

FORMAT_VERSION = 1

MQTT_HOST = os.getenv("TESVOR_MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.getenv("TESVOR_MQTT_PORT", "1883"))
MQTT_USER = os.getenv("TESVOR_MQTT_USER", "")
MQTT_PASSWORD = os.getenv("TESVOR_MQTT_PASSWORD", "")
TOPIC_PREFIX = os.getenv("TESVOR_TOPIC_PREFIX", "tesvor/x500").strip("/")

MAP_DIR = Path(os.getenv("TESVOR_MAP_DIR", "./tesvor-map"))
KEEP_RUNS = int(os.getenv("TESVOR_KEEP_RUNS", "30"))        # 0 = unbegrenzt
MIN_PACKETS = int(os.getenv("TESVOR_MIN_PACKETS", "5"))     # kürzere Fahrten werden verworfen

# DP-Nummer → Name des Ereignisses in der Zeitleiste (Bedeutungen: wbr3/protokoll.md, Abschnitt 7)
EVENT_DPS = {3: "mode", 5: "status", 6: "battery", 14: "suction", 16: "area", 17: "clean_time", 18: "fault"}
SEED_EVENTS = ("status", "mode", "battery", "suction")   # beim Fahrtbeginn mit dem letzten Wert vorbelegen
STATUS_ACTIVE = {1, 2, 3, 4, 6, 7}   # reinigt, Kante, Rückfahrt, Spot, Handsteuerung
STATUS_DONE = {0, 5}                 # Standby, lädt → Fahrt zu Ende (bis sie fortgesetzt wird)


def log(msg: str) -> None:
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts).isoformat(timespec="seconds")


def save_json_atomic(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def parse_points(raw: bytes) -> list:
    """Punktdaten eines 0x28-Pakets (ohne Stream-ID und Paketnummer) als flache Liste x, y, Typ, …"""
    n = len(raw) - len(raw) % 3
    return list(raw[:n])


class MapStore:
    """Hält die laufende Fahrt und schreibt index.json und runs/*.json."""

    def __init__(self, out_dir: Path, autosave: bool = True):
        self.out = out_dir
        self.runs_dir = out_dir / "runs"
        self.index_file = out_dir / "index.json"
        self.autosave = autosave
        self.run = None        # laufende Fahrt (dict wie in der Datei)
        self.run_path = None
        self.last = {}         # letzter bekannter Wert je Ereignisname
        self.resume = []       # Ereignisse, die eine beendete Fahrt fortsetzen, sobald Pakete kommen
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.index = self._load_json(self.index_file) or {}
        self.index.setdefault("runs", [])
        self._resume_last_run()

    # ---------- Dateien ----------
    @staticmethod
    def _load_json(path: Path):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _resume_last_run(self) -> None:
        """Nach einem Neustart des Writers in die letzte, noch offene Fahrt weiterschreiben."""
        if not self.index["runs"]:
            return
        entry = self.index["runs"][0]
        path = self.out / entry["file"]
        run = self._load_json(path)
        if run and not run.get("closed"):
            self.run, self.run_path = run, path
            log(f"[RUN] setze Fahrt {entry['file']} fort")

    def _summary(self, run: dict, path: Path) -> dict:
        last = {}
        for t, kind, value in run["events"]:
            last[kind] = value
        dur = max([p[0] for p in run["packets"][-1:]] + [e[0] for e in run["events"][-1:]] + [0])
        return {
            "file": path.relative_to(self.out).as_posix(),
            "stream_id": run["stream_id"],
            "started": run["started"],
            "ended": run.get("ended"),
            "closed": run.get("closed", False),
            "updated": run.get("updated"),
            "duration_s": round(dur / 1000),
            "packets": len(run["packets"]),
            "area": last.get("area"),
            "clean_time": last.get("clean_time"),
            "status": last.get("status"),
            "modes": sorted({v for _, k, v in run["events"] if k == "mode" and v not in (0, 5)}),
            "record": run.get("record"),
        }

    def _write_index(self) -> None:
        self.index["version"] = FORMAT_VERSION
        self.index["updated"] = iso(time.time())
        save_json_atomic(self.index_file, self.index)

    def _update_index_entry(self, run: dict, path: Path) -> None:
        entry = self._summary(run, path)
        runs = [r for r in self.index["runs"] if r["file"] != entry["file"]]
        runs.append(entry)
        runs.sort(key=lambda r: r["started"], reverse=True)
        self.index["runs"] = runs

    def save(self, run: dict = None, path: Path = None) -> None:
        run = run or self.run
        path = path or self.run_path
        if run is None:
            return
        save_json_atomic(path, run)
        self._update_index_entry(run, path)
        self._write_index()

    def flush(self) -> None:
        if self.run is not None:
            self.save()
        self._write_index()

    def _prune(self) -> None:
        keep = self.index["runs"] if KEEP_RUNS <= 0 else self.index["runs"][:KEEP_RUNS]
        for r in self.index["runs"][len(keep):]:
            (self.out / r["file"]).unlink(missing_ok=True)
            log(f"[PRUNE] {r['file']}")
        self.index["runs"] = keep

    # ---------- Fahrten ----------
    def _new_run(self, stream_id: int, ts: float) -> None:
        self._close_run("nächste Fahrt", ts)
        self.resume = []
        name = f"{datetime.fromtimestamp(ts):%Y-%m-%d_%H-%M-%S}_s{stream_id}.json"
        self.run_path = self.runs_dir / name
        self.run = {
            "version": FORMAT_VERSION,
            "stream_id": stream_id,
            "started": iso(ts),
            "start_ts": ts,
            "ended": None,
            "closed": False,
            "packet_total": None,
            "record": None,
            "packets": [],
            "events": [[0, k, self.last[k]] for k in SEED_EVENTS if k in self.last],
        }
        log(f"[RUN] neue Fahrt, Stream {stream_id} → {name}")
        if self.autosave:
            self.save()

    def _close_run(self, reason: str, ts: float) -> None:
        run = self.run
        if run is None:
            return
        run["closed"] = True
        if run["ended"] is None:
            run["ended"] = iso(ts)
        self.run = None
        if len(run["packets"]) < MIN_PACKETS and not run.get("record"):
            self.run_path.unlink(missing_ok=True)
            self.index["runs"] = [r for r in self.index["runs"] if r["file"] != self.run_path.relative_to(self.out).as_posix()]
            log(f"[RUN] Stream {run['stream_id']} verworfen ({len(run['packets'])} Pakete, {reason})")
        else:
            log(f"[RUN] Stream {run['stream_id']} abgeschlossen ({len(run['packets'])} Pakete, {reason})")
            self.save(run, self.run_path)
        self._prune()
        self._write_index()

    def _t(self, ts: float) -> int:
        return max(0, int(round((ts - self.run["start_ts"]) * 1000)))

    # ---------- Eingänge ----------
    def on_stream_start(self, stream_id: int, ts: float) -> None:
        if self.run is not None and self.run["stream_id"] == stream_id and not self.run["packets"]:
            return   # doppelt gemeldet
        self._new_run(stream_id, ts)

    def on_stream_end(self, stream_id: int, total: int, ts: float) -> None:
        if self.run is not None and self.run["stream_id"] == stream_id:
            self.run["packet_total"] = total
            self._close_run("0x29", ts)
            return
        # Fahrt schon abgeschlossen (z. B. Writer neu gestartet): Paketzahl nachtragen
        for entry in self.index["runs"]:
            if entry["stream_id"] == stream_id:
                path = self.out / entry["file"]
                run = self._load_json(path)
                if run and run.get("packet_total") != total:
                    run["packet_total"] = total
                    run["closed"] = True
                    self.save(run, path)
                break

    def on_packet(self, stream_id: int, number: int, points: list, ts: float) -> None:
        if self.run is None or self.run["stream_id"] != stream_id:
            self._new_run(stream_id, ts)     # Start verpasst (Writer später gestartet)
        if self.resume and self.run["ended"] is not None:
            self.run["ended"] = None         # nach Pause fortgesetzt
            self.run["events"].extend([self._t(t), k, v] for t, k, v in self.resume)
        self.resume = []
        packets = self.run["packets"]
        if any(p[1] == number for p in packets[-20:]):
            return   # Wiederholung
        packets.append([self._t(ts), number, points])
        self.run["updated"] = iso(ts)
        if self.autosave:
            self.save()

    def on_dp(self, dp: int, value, ts: float) -> None:
        if dp == 15:
            self._on_record(str(value))
            return
        kind = EVENT_DPS.get(dp)
        if kind is None:
            return
        try:
            value = int(value)
        except (TypeError, ValueError):
            return
        self.last[kind] = value
        run = self.run
        if run is None:
            return
        if run["ended"] is not None:
            # Fahrt ist beendet. Ein neuer aktiver Zustand gehört entweder zur nächsten Fahrt
            # (dann kommt gleich 0x27) oder setzt diese fort (dann kommen Pakete mit ihrer ID).
            if kind == "status" and value in STATUS_ACTIVE:
                self.resume = [[ts, kind, value]]
            elif self.resume:
                self.resume.append([ts, kind, value])
            return                           # z. B. Akkuanstieg beim Laden nicht mitschreiben
        run["events"].append([self._t(ts), kind, value])
        if kind == "status" and value in STATUS_DONE:
            run["ended"] = iso(ts)
        run["updated"] = iso(ts)
        if self.autosave:
            self.save()

    def _on_record(self, text: str) -> None:
        """DP 15 "MMMAAAKKKKK": Dauer, Fläche (m²), Karten-ID = Stream-ID der vorigen Fahrt."""
        if not re.fullmatch(r"\d{11}", text):
            return
        rec = {"raw": text, "minutes": int(text[:3]), "area_m2": int(text[3:6]), "map_id": int(text[6:])}
        if self.run is not None and self.run["stream_id"] == rec["map_id"]:
            self.run["record"] = rec
            if self.autosave:
                self.save()
            return
        for entry in self.index["runs"]:
            if entry["stream_id"] == rec["map_id"]:
                path = self.out / entry["file"]
                run = self._load_json(path)
                if run is not None:
                    run["record"] = rec
                    self.save(run, path)
                    log(f"[RUN] Protokoll für Stream {rec['map_id']}: {text}")
                return


def handle_map_frame(store: MapStore, cmd: int, data: bytes, ts: float) -> None:
    if cmd == 0x27 and len(data) >= 2:
        store.on_stream_start((data[0] << 8) | data[1], ts)
    elif cmd == 0x28 and len(data) >= 6:
        store.on_packet((data[0] << 8) | data[1], int.from_bytes(data[2:6], "big"), parse_points(data[6:]), ts)
    elif cmd == 0x29 and len(data) >= 2:
        total = int.from_bytes(data[2:6], "big") if len(data) >= 6 else None
        store.on_stream_end((data[0] << 8) | data[1], total, ts)


# ---------------------------------------------------------------- MQTT
def hex_bytes(text: str) -> bytes:
    return bytes.fromhex(re.sub(r"[^0-9A-Fa-f]", "", text or ""))


def on_mqtt_message(store: MapStore, topic: str, payload: bytes, ts: float = None) -> None:
    ts = time.time() if ts is None else ts
    text = payload.decode("utf-8", errors="replace").strip()
    rest = topic[len(TOPIC_PREFIX) + 1:] if topic.startswith(TOPIC_PREFIX + "/") else None
    if rest == "map/raw":
        try:
            msg = json.loads(text)
        except ValueError:
            log(f"[WARN] map/raw kein JSON: {text[:80]}")
            return
        cmd = {"start": 0x27, "data": 0x28, "end": 0x29}.get(msg.get("cmd"))
        if cmd is not None:
            handle_map_frame(store, cmd, hex_bytes(msg.get("hex", "")), ts)
    elif rest is not None and rest.startswith("dp/"):
        try:
            dp = int(rest[3:])
        except ValueError:
            return
        store.on_dp(dp, text, ts)


def run_mqtt(store: MapStore) -> None:
    import paho.mqtt.client as mqtt

    try:   # paho-mqtt 2.x
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="tesvor-map-writer")
    except AttributeError:   # paho-mqtt 1.x
        client = mqtt.Client(client_id="tesvor-map-writer")
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASSWORD)

    def on_connect(c, userdata, flags, rc, *args):
        log(f"[MQTT] verbunden mit {MQTT_HOST}:{MQTT_PORT} ({rc}), Präfix {TOPIC_PREFIX}")
        c.subscribe(f"{TOPIC_PREFIX}/map/raw")
        c.subscribe(f"{TOPIC_PREFIX}/dp/+")

    def on_message(c, userdata, msg):
        try:
            on_mqtt_message(store, msg.topic, msg.payload)
        except Exception as e:   # ein kaputtes Paket darf den Writer nicht beenden
            log(f"[FEHLER] {msg.topic}: {e!r}")

    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=60)
    client.on_disconnect = lambda c, *args: log("[MQTT] Verbindung getrennt, versuche es erneut")
    log(f"[MQTT] verbinde mit {MQTT_HOST}:{MQTT_PORT}, Daten nach {store.out.resolve()}")
    client.connect_async(MQTT_HOST, MQTT_PORT, 60)   # Broker noch nicht erreichbar: weiter versuchen
    client.loop_forever(retry_first_connection=True)


# ---------------------------------------------------------------- Log-Import
LOG_LINE = re.compile(r"^\[(\d{1,2}):(\d{2}):(\d{2})(?:\.(\d+))?\].*?<<<\s*((?:[0-9A-Fa-f]{2}\s*)+)")


def iter_frames(raw: bytes):
    """Tuya-Frames 55 AA VER CMD LEN DATA CHK aus einer Bytefolge (mehrere Frames pro Zeile möglich)."""
    i = 0
    while i + 7 <= len(raw):
        if raw[i] != 0x55 or raw[i + 1] != 0xAA:
            i += 1
            continue
        n = (raw[i + 4] << 8) | raw[i + 5]
        end = i + 6 + n          # Index des Prüfsummenbytes
        if end >= len(raw):
            return
        frame = raw[i:end + 1]
        if sum(frame[:-1]) & 0xFF == frame[-1]:
            yield frame[3], frame[6:end]
            i = end + 1
        else:
            i += 1


def iter_dps(data: bytes):
    j = 0
    while j + 4 <= len(data):
        dp, typ, n = data[j], data[j + 1], (data[j + 2] << 8) | data[j + 3]
        v = data[j + 4:j + 4 + n]
        if len(v) < n:
            return
        if typ == 3:
            value = v.decode("ascii", errors="replace")
        elif typ == 0 or n > 4:
            value = v.hex()
        else:
            value = int.from_bytes(v, "big")
        yield dp, value
        j += 4 + n


def import_log(store: MapStore, path: Path, day: datetime) -> None:
    prev = None
    base = day.replace(hour=0, minute=0, second=0, microsecond=0)
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = LOG_LINE.match(line)
        if not m:
            continue
        h, mi, s, frac, hexdata = m.groups()
        ts = (base + timedelta(hours=int(h), minutes=int(mi), seconds=int(s),
                               microseconds=int((frac or "0").ljust(6, "0")[:6]))).timestamp()
        if prev is not None and ts < prev - 12 * 3600:   # über Mitternacht
            base += timedelta(days=1)
            ts += 86400
        prev = ts
        for cmd, data in iter_frames(hex_bytes(hexdata)):
            if cmd in (0x27, 0x28, 0x29):
                handle_map_frame(store, cmd, data, ts)
            elif cmd == 0x07:
                for dp, value in iter_dps(data):
                    store.on_dp(dp, value, ts)


# ---------------------------------------------------------------- Start
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=MAP_DIR, help=f"Zielordner (Standard: {MAP_DIR})")
    ap.add_argument("--import-log", type=Path, nargs="+", metavar="LOG",
                    help="ESPHome-Logs einlesen statt MQTT zu abonnieren")
    ap.add_argument("--date", help="Datum der Logs (JJJJ-MM-TT), Standard: Änderungsdatum der Datei")
    args = ap.parse_args()

    if args.import_log:
        store = MapStore(args.out, autosave=False)
        for path in args.import_log:
            day = datetime.strptime(args.date, "%Y-%m-%d") if args.date else datetime.fromtimestamp(path.stat().st_mtime)
            log(f"[IMPORT] {path} ({day:%Y-%m-%d})")
            import_log(store, path, day)
        store.flush()
        log(f"[IMPORT] fertig: {len(store.index['runs'])} Fahrten in {args.out / 'index.json'}")
        return

    store = MapStore(args.out)
    try:
        run_mqtt(store)
    except KeyboardInterrupt:
        store.flush()


if __name__ == "__main__":
    main()
