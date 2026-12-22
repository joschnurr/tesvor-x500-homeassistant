"""Tests für den Karten-Writer, ohne Broker und ohne paho-mqtt: python3 -m unittest discover tests"""
import json
import os
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path

for name in ("paho", "paho.mqtt", "paho.mqtt.client"):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["paho"].mqtt = sys.modules["paho.mqtt"]
sys.modules["paho.mqtt"].client = sys.modules["paho.mqtt.client"]
os.environ["TESVOR_MAP_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).parent.parent / "docker/tesvor-map/app"))
import tesvor_map_writer as w  # noqa: E402


def punkte(von, bis):
    return json.dumps({"p": [[i, i, i, 1] for i in range(von, bis)]})


class WriterTest(unittest.TestCase):
    def setUp(self):
        w.BASE_DIR = Path(tempfile.mkdtemp())
        w.DEVICES_FILE = w.BASE_DIR / "devices.json"
        w.devices.clear()

    def neustart(self):
        w.devices.clear()
        return w.get_device("x500")

    def stand(self, d):
        return json.loads(d.current_file.read_text())

    def fahrt(self, bis=500):
        d = w.get_device("x500")
        d.on_state("cleaning")
        d.on_points(punkte(0, bis))
        return d

    def test_neustart_mitten_in_der_fahrt_setzt_die_route_fort(self):
        beginn = self.stand(self.fahrt())["started"]
        d = self.neustart()
        d.on_state("cleaning")
        d.on_points(punkte(500, 510))
        self.assertEqual(self.stand(d)["point_count"], 510)
        self.assertEqual(self.stand(d)["started"], beginn)

    def test_roboter_dockt_waehrend_der_writer_steht(self):
        self.fahrt()
        d = self.neustart()
        d.on_state("charging")
        self.assertEqual(len(list(d.archive_dir.glob("*.json"))), 1)

    def test_archivierte_fahrt_wird_nicht_fortgesetzt(self):
        self.fahrt().on_state("charging")
        d = self.neustart()
        d.on_state("charging")
        self.assertEqual(len(list(d.archive_dir.glob("*.json"))), 1)
        d.on_state("cleaning")
        d.on_points(punkte(0, 3))
        self.assertEqual(self.stand(d)["point_count"], 3)

    def test_alte_fahrt_wird_nicht_fortgesetzt(self):
        d = self.fahrt()
        s = self.stand(d)
        s["updated"] = (datetime.now() - timedelta(hours=5)).isoformat(timespec="seconds")
        d.current_file.write_text(json.dumps(s))
        d = self.neustart()
        d.on_state("cleaning")
        self.assertEqual(self.stand(d)["point_count"], 0)

    def test_beschaedigte_dateien_verhindern_den_start_nicht(self):
        d = self.fahrt()
        for inhalt in ("{kaputt", "[]", '{"points": 1}', '{"started": "x", "updated": 5, "points": [null]}'):
            d.current_file.write_text(inhalt)
            self.neustart().on_state("cleaning")

    def test_ungueltige_nachrichten_werden_uebersprungen(self):
        d = self.fahrt(5)
        for text in ("kein json", "[1,2]", "3", '{"p":null}', '{"p":[["a",1,2,3],[5,null,2,3],[1,2],7]}'):
            d.on_points(text)
        d.on_points('{"p":[["a",1,2,3],[9,1,2,3]]}')
        self.assertEqual(self.stand(d)["point_count"], 6)


if __name__ == "__main__":
    unittest.main()
