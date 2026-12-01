import importlib.util
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(rel_path, mod_name):
    spec = importlib.util.spec_from_file_location(mod_name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class BatteryApiTest(unittest.TestCase):
    def setUp(self):
        self.saved_mods = {
            k: sys.modules.get(k)
            for k in (
                "oreoOS",
                "oreoOS.api",
                "oreoOS.theme",
                "oreoOS.timeutil",
                "oreoOS.netsvc",
                "oreoOS.home",
                "oreoWare.battery",
            )
        }
        self.addCleanup(self._restore_mods)

        import time as _std_time
        self._had_ticks_ms = hasattr(_std_time, "ticks_ms")
        self._had_ticks_diff = hasattr(_std_time, "ticks_diff")
        self._orig_ticks_ms = getattr(_std_time, "ticks_ms", None)
        self._orig_ticks_diff = getattr(_std_time, "ticks_diff", None)
        if not self._had_ticks_ms:
            _std_time.ticks_ms = lambda: int(_std_time.monotonic() * 1000)
        if not self._had_ticks_diff:
            _std_time.ticks_diff = lambda a, b: a - b

        api_mod = _load("oreoOS/api.py", "oreoOS.api")
        theme_mod = _load("oreoOS/theme.py", "oreoOS.theme")
        timeutil_mod = types.ModuleType("oreoOS.timeutil")
        timeutil_mod.now = lambda: (2026, 12, 1, 12, 0, 0, 1, 335)

        netsvc_mod = types.ModuleType("oreoOS.netsvc")
        netsvc_mod.status = lambda: ("off", 0)
        netsvc_mod.poll = lambda: None

        pkg = types.ModuleType("oreoOS")
        pkg.api = api_mod
        pkg.theme = theme_mod
        pkg.timeutil = timeutil_mod
        pkg.netsvc = netsvc_mod
        pkg.App = _load("oreoOS/app.py", "oreoOS.app").App

        sys.modules["oreoOS"] = pkg
        sys.modules["oreoOS.api"] = api_mod
        sys.modules["oreoOS.theme"] = theme_mod
        sys.modules["oreoOS.timeutil"] = timeutil_mod
        sys.modules["oreoOS.netsvc"] = netsvc_mod
        sys.modules.pop("oreoWare.battery", None)

        self.api = api_mod
        self.home_mod = _load("oreoOS/home.py", "oreoOS.home")

    def _restore_mods(self):
        import time as _std_time
        if not self._had_ticks_ms and hasattr(_std_time, "ticks_ms"):
            delattr(_std_time, "ticks_ms")
        elif self._had_ticks_ms:
            _std_time.ticks_ms = self._orig_ticks_ms
        if not self._had_ticks_diff and hasattr(_std_time, "ticks_diff"):
            delattr(_std_time, "ticks_diff")
        elif self._had_ticks_diff:
            _std_time.ticks_diff = self._orig_ticks_diff

        for k, v in self.saved_mods.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v

    def test_home_does_not_import_oreoware_battery(self):
        src = (ROOT / "oreoOS" / "home.py").read_text()
        self.assertNotIn("oreoWare.battery", src)
        self.assertNotIn("from oreoWare import battery", src)

    def test_home_falls_back_to_85_without_adc(self):
        home = self.home_mod.Home([])
        self.assertEqual(home._battery_pct, 85)
        home.on_enter(types.SimpleNamespace(adc=None))
        self.assertEqual(home._battery_pct, 85)

    def test_home_reads_battery_percent_via_os_adc(self):
        class FakeADC(self.api.ADC):
            def __init__(self, pct):
                self._pct = pct

            def battery_voltage(self):
                return 3.75

            def battery_percent(self):
                return self._pct

        adc = FakeADC(62)
        os_stub = types.SimpleNamespace(adc=adc)
        home = self.home_mod.Home([])
        home.on_enter(os_stub)
        self.assertEqual(home._battery_pct, 62)

        adc._pct = 45
        home._last_batt_ms = -40000
        home.update(0.016)
        self.assertEqual(home._battery_pct, 45)
        self.assertTrue(home._status_dirty)

    def test_home_reads_battery_voltage_via_api_helper(self):
        class VoltageOnlyADC(self.api.ADC):
            def battery_voltage(self):
                return 3.75

        home = self.home_mod.Home([])
        home.on_enter(types.SimpleNamespace(adc=VoltageOnlyADC()))
        self.assertGreater(home._battery_pct, 0)
        self.assertLess(home._battery_pct, 100)


if __name__ == "__main__":
    unittest.main()
