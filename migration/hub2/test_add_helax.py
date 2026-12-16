"""Offline checks with disposable radio data, no real service or network calls."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


HERE = Path(__file__).parent
SPEC = importlib.util.spec_from_file_location("helax", HERE / "add-helax.py")
app = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(app)


class HelaxTest(unittest.TestCase):
    def setUp(self):
        target = tempfile.TemporaryDirectory()
        self.addCleanup(target.cleanup)
        root = Path(target.name).resolve()
        self.web, self.lcd = root / "stations.json", root / "state.json"
        self.defaults = json.loads((HERE / "radio-stations.json").read_bytes())
        old = self.defaults["stations"][:-1]
        self.web.write_text(json.dumps(dict(stations=old, volume=10)))
        self.lcd.write_text(json.dumps(dict(stations=old, volume=53, muted=True, last_id="zun")))
        self.lcd.chmod(0o600)
        self.backup = root / "backup"
        self.running = False
        for mock in (patch.object(app, "WEB", self.web), patch.object(app, "LCD", self.lcd),
                     patch.object(app, "status", self.status), patch.object(app.os, "geteuid", return_value=0),
                     patch.object(app.tempfile, "mkdtemp", side_effect=self.make_backup),
                     patch.object(app.time, "sleep")):
            mock.start()
            self.addCleanup(mock.stop)
        ops = patch.object(app, "service")
        self.service = ops.start()
        self.addCleanup(ops.stop)

    def make_backup(self, **kw):
        self.backup.mkdir()
        return self.backup

    def status(self, path):
        data = json.loads(path.read_bytes())
        if path == self.lcd:
            data.update(playing=self.running, starting=False)
            data["stations"] = [{"id": s["id"], "name": s["name"]} for s in data["stations"]]
        return data

    def test_apply_twice(self):
        originals = {p: p.read_bytes() for p in (self.web, self.lcd)}
        app.run(True)
        app.run(True)
        for p, original in originals.items():
            previous = json.loads(original)
            self.assertEqual(json.loads(p.read_bytes()), dict(previous, stations=self.defaults["stations"]))
            self.assertEqual((self.backup / p.name).read_bytes(), original)
        self.assertEqual(self.lcd.stat().st_mode & 0o777, 0o600)
        self.assertEqual([c.args[0] for c in self.service.call_args_list], ["is-active", "stop", "start"])

    def test_no_changes_on_check_or_busy(self):
        original = self.lcd.read_bytes()
        app.run(False)
        self.service.assert_not_called()
        self.running = True
        with self.assertRaises(RuntimeError):
            app.run(True)
        self.assertEqual(self.lcd.read_bytes(), original)
        self.assertFalse(self.backup.exists())
        self.service.assert_called_once_with("is-active")

    def test_conflict_or_full_does_not_hide_presets(self):
        for stations in ([dict(app.HELAX, id="different")], [dict(id=str(n), name=str(n)) for n in range(4)]):
            self.lcd.write_text(json.dumps(dict(stations=stations)))
            with self.assertRaises(ValueError):
                app.run(True)
        self.assertFalse(self.backup.exists())
        self.service.assert_not_called()

    def test_failed_confirmation_rolls_back_both(self):
        old = [p.read_bytes() for p in (self.web, self.lcd)]
        with patch.object(app, "verify", side_effect=RuntimeError("confirmation failed")):
            with self.assertRaisesRegex(RuntimeError, "confirmation failed"):
                app.run(True)
        self.assertEqual([p.read_bytes() for p in (self.web, self.lcd)], old)
        self.assertEqual([c.args[0] for c in self.service.call_args_list],
                         ["is-active", "stop", "start", "stop", "start"])

    def test_dashboard_only_does_not_restart_audio(self):
        self.lcd.write_bytes(app.merged(self.lcd, self.lcd.read_bytes()))
        self.running = True
        app.run(True)
        self.service.assert_not_called()


if __name__ == "__main__":
    unittest.main(buffer=True)
