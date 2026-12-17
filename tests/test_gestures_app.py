
"""Hardware-free tests for the Gestures app's button controls."""

import importlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class FakeOS:
    def __init__(self):
        self.settings = {}
        self.quit_calls = 0

    def settings_get(self, key, default=None):
        return self.settings.get(key, default)

    def settings_set(self, key, value):
        self.settings[key] = value

    def quit(self):
        self.quit_calls += 1


class GesturesAppTest(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT))
        self.addCleanup(sys.path.remove, str(ROOT))
        oreo_os = importlib.import_module("oreoOS")
        oreo_app = importlib.import_module("oreoOS.app")
        oreo_os.App = oreo_app.App
        self.mod = importlib.import_module(
            "apps_market.gestures.src.app"
        )
        self.api = importlib.import_module("oreoOS.api")

        self.os_obj = FakeOS()
        self.app = self.mod.App()
        self.app.on_enter(self.os_obj)

    def test_b_exits_the_app(self):
        self.app.on_button_press(self.api.BTN_B)

        self.assertEqual(self.os_obj.quit_calls, 1)

    def test_up_and_down_still_navigate(self):
        self.app.on_button_press(self.api.BTN_UP)
        self.assertEqual(
            self.app._sel,
            self.app.ROWS[-1]
        )

        self.app.on_button_press(self.api.BTN_DOWN)
        self.assertEqual(
            self.app._sel,
            self.app.ROW_MASTER
        )

    def test_a_still_toggles_selected_setting(self):
        self.assertFalse(
            self.os_obj.settings_get("gestures_enabled", False)
        )

        self.app.on_button_press(self.api.BTN_A)

        self.assertTrue(
            self.os_obj.settings_get("gestures_enabled", False)
        )


if __name__ == "__main__":
    unittest.main()
    