"""Tests für den Karten-Writer der WBR3-Variante (wbr3/tesvor-map), ohne Broker und ohne paho-mqtt."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

# Eigener Modulname, weil der WeBack-Writer ebenfalls tesvor_map_writer heißt
PFAD = Path(__file__).parent.parent / "wbr3/tesvor-map/app/tesvor_map_writer.py"
spec = importlib.util.spec_from_file_location("tesvor_map_writer_wbr3", PFAD)
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)

T0 = 1_700_000_000.0


def raw(cmd, hexdaten, laenge=None):
    nachricht = {"cmd": cmd, "hex": hexdaten}
    if laenge is not None:
        nachricht["len"] = laenge
    return json.dumps(nachricht).encode()


def paket(stream, nummer, punkte):
    daten = bytes([stream >> 8, stream & 0xFF]) + nummer.to_bytes(4, "big") + bytes(punkte)
    return raw("data", daten.hex().upper(), len(daten))


def rahmen(cmd, daten):
    """Tuya-Rahmen vom Roboter (Version 0x03) mit Prüfsumme."""
    f = bytes([0x55, 0xAA, 0x03, cmd, len(daten) >> 8, len(daten) & 0xFF]) + bytes(daten)
    return f + bytes([sum(f) & 0xFF])


class WriterWbr3Test(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp())
        self.store = w.MapStore(self.out)
        self.p = w.TOPIC_PREFIX

    def senden(self, thema, payload, ts):
        w.on_mqtt_message(self.store, f"{self.p}/{thema}", payload, ts)

    def index(self):
        return json.loads((self.out / "index.json").read_text(encoding="utf-8"))

    def test_fahrt_mit_paketen_und_ende(self):
        self.senden("dp/5", b"1", T0)
        self.senden("map/raw", raw("start", "00 11 "), T0)
        for n in range(6):
            self.senden("map/raw", paket(0x11, n, [128 + n, 128, 0, 128 + n, 128, 2]), T0 + 2 * n)
        self.senden("dp/16", b"4", T0 + 11)
        self.senden("map/raw", raw("end", "00 11 00 00 00 06 "), T0 + 12)

        runs = self.index()["runs"]
        self.assertEqual(len(runs), 1)
        eintrag = runs[0]
        self.assertEqual(eintrag["stream_id"], 0x11)
        self.assertEqual(eintrag["packets"], 6)
        self.assertTrue(eintrag["closed"])
        self.assertEqual(eintrag["area"], 4)
        fahrt = json.loads((self.out / eintrag["file"]).read_text(encoding="utf-8"))
        self.assertEqual(fahrt["packet_total"], 6)
        self.assertEqual(fahrt["packets"][0][2], [128, 128, 0, 128, 128, 2])
        self.assertIn([0, "status", 1], fahrt["events"])

    def test_kurze_fahrt_wird_verworfen(self):
        self.senden("map/raw", raw("start", "00 12 "), T0)
        self.senden("map/raw", paket(0x12, 0, [128, 128, 0]), T0 + 1)
        self.senden("map/raw", raw("end", "00 12 00 00 00 01 "), T0 + 2)
        self.assertEqual(self.index()["runs"], [])
        self.assertEqual(list((self.out / "runs").iterdir()), [])

    def test_doppeltes_paket_zaehlt_einmal(self):
        self.senden("map/raw", raw("start", "00 13 "), T0)
        self.senden("map/raw", paket(0x13, 0, [128, 128, 0]), T0 + 1)
        self.senden("map/raw", paket(0x13, 0, [128, 128, 0]), T0 + 2)
        self.assertEqual(len(self.store.run["packets"]), 1)

    def test_kaputtes_json_beendet_nichts(self):
        self.senden("map/raw", b"kein json", T0)
        self.assertIsNone(self.store.run)

    def test_fremdes_praefix_wird_ignoriert(self):
        w.on_mqtt_message(self.store, "anderer/roboter/map/raw", raw("start", "00 14 "), T0)
        self.assertIsNone(self.store.run)

    def test_log_import(self):
        zeilen = [
            f"[10:00:00.000][D][tuya:260]: <<< {rahmen(0x27, [0x00, 0x15]).hex(' ').upper()}",
        ]
        for n in range(5):
            daten = [0x00, 0x15] + list(n.to_bytes(4, "big")) + [128 + n, 128, 0]
            zeilen.append(f"[10:00:{2 * n + 1:02d}.000][D][tuya:260]: <<< {rahmen(0x28, daten).hex(' ').upper()}")
        # DP 6 (Akku, value) = 87
        zeilen.append(f"[10:00:20.000][D][tuya:260]: <<< {rahmen(0x07, [6, 2, 0, 4, 0, 0, 0, 87]).hex(' ').upper()}")
        zeilen.append(f"[10:00:21.000][D][tuya:260]: <<< {rahmen(0x29, [0x00, 0x15, 0, 0, 0, 5]).hex(' ').upper()}")
        log = self.out / "mitschnitt.log"
        log.write_text("\n".join(zeilen), encoding="utf-8")

        store = w.MapStore(self.out / "import", autosave=False)
        from datetime import datetime
        w.import_log(store, log, datetime(2026, 12, 5))
        store.flush()
        runs = store.index["runs"]
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["stream_id"], 0x15)
        self.assertEqual(runs[0]["packets"], 5)
        self.assertTrue(runs[0]["started"].startswith("2026-12-05T10:00:00"))


if __name__ == "__main__":
    unittest.main()
