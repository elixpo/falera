"""Hardware-free tests for the Bluetooth bond store in oreoOS/bonds.py.

Run from the repository root with only the standard library:

    python3 -m unittest tests.test_bonds -v
    python3 -m unittest discover -s tests

The module is loaded straight from its file so that importing it does not pull
in the rest of the oreoOS package (the launcher expects a badge).
"""

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(relative_path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bonds = load("oreoOS/bonds.py", "oreo_bonds_under_test")


class BondsStoreTest(unittest.TestCase):
    def setUp(self):
        self._orig_cwd = os.getcwd()
        self._tmpdir = tempfile.TemporaryDirectory()
        os.chdir(self._tmpdir.name)
        bonds._state = None

    def tearDown(self):
        bonds._state = None
        os.chdir(self._orig_cwd)
        self._tmpdir.cleanup()

    def test_add_uppercases_mac_and_updates_existing_without_duplicating(self):
        self.assertTrue(bonds.add("aa:bb:cc:dd:ee:ff", "Headphones", "audio"))
        self.assertEqual(bonds.count(), 1)

        stored = bonds.list_bonds()
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["mac"], "AA:BB:CC:DD:EE:FF")
        self.assertEqual(stored[0]["name"], "Headphones")
        self.assertEqual(stored[0]["kind"], "audio")

        self.assertTrue(bonds.add("aA:Bb:cC:Dd:eE:Ff", "Earbuds", "ble"))
        self.assertEqual(bonds.count(), 1)
        stored = bonds.list_bonds()
        self.assertEqual(stored[0]["mac"], "AA:BB:CC:DD:EE:FF")
        self.assertEqual(stored[0]["name"], "Earbuds")
        self.assertEqual(stored[0]["kind"], "ble")

    def test_add_refuses_empty_mac(self):
        self.assertFalse(bonds.add("", "Empty"))
        self.assertFalse(bonds.add(None, "None"))
        self.assertEqual(bonds.count(), 0)

    def test_fourth_distinct_device_is_refused(self):
        self.assertTrue(bonds.add("00:00:00:00:00:01", "Dev1"))
        self.assertTrue(bonds.add("00:00:00:00:00:02", "Dev2"))
        self.assertTrue(bonds.add("00:00:00:00:00:03", "Dev3"))
        self.assertEqual(bonds.count(), 3)

        self.assertFalse(bonds.add("00:00:00:00:00:04", "Dev4"))
        self.assertEqual(bonds.count(), 3)
        self.assertFalse(bonds.is_paired("00:00:00:00:00:04"))

    def test_is_paired_case_insensitive_and_false_for_empty(self):
        bonds.add("11:22:33:44:55:66", "Keyboard", "hid")

        self.assertTrue(bonds.is_paired("11:22:33:44:55:66"))
        self.assertTrue(bonds.is_paired("11:22:33:44:55:66".lower()))
        self.assertTrue(bonds.is_paired("11:22:33:44:55:66".title()))
        self.assertFalse(bonds.is_paired("AA:BB:CC:DD:EE:FF"))
        self.assertFalse(bonds.is_paired(""))
        self.assertFalse(bonds.is_paired(None))

    def test_remove_deletes_bond_and_matching_secrets_only(self):
        mac_a = "AA:BB:CC:DD:EE:01"
        mac_b = "AA:BB:CC:DD:EE:02"
        bonds.add(mac_a, "PeerA")
        bonds.add(mac_b, "PeerB")

        key_a1 = bytes.fromhex("00AABBCCDDEE01")
        key_a2 = bytes.fromhex("FFAABBCCDDEE0199")
        key_b = bytes.fromhex("00AABBCCDDEE02")
        bonds.set_secret(1, key_a1, b"ltk-a1")
        bonds.set_secret(2, key_a2, b"irk-a2")
        bonds.set_secret(1, key_b, b"ltk-b")

        self.assertTrue(bonds.remove(mac_a.lower()))
        self.assertFalse(bonds.is_paired(mac_a))
        self.assertTrue(bonds.is_paired(mac_b))
        self.assertEqual(bonds.count(), 1)

        self.assertIsNone(bonds.get_secret(1, 0, key_a1))
        self.assertIsNone(bonds.get_secret(2, 0, key_a2))
        self.assertEqual(bonds.get_secret(1, 0, key_b), b"ltk-b")
        self.assertFalse(bonds.remove(mac_a))

    def test_set_secret_none_deletes_and_get_secret_iterates_by_type(self):
        k1 = b"\x01\x02"
        k2 = b"\x03\x04"
        k_other = b"\x05\x06"

        self.assertTrue(bonds.set_secret(1, k1, b"val1"))
        self.assertTrue(bonds.set_secret(2, k_other, b"other"))
        self.assertTrue(bonds.set_secret(1, k2, b"val2"))

        self.assertEqual(bonds.get_secret(1, 0, k1), b"val1")
        self.assertEqual(bonds.get_secret(1, 0, None), (k1, b"val1"))
        self.assertEqual(bonds.get_secret(1, 1, None), (k2, b"val2"))
        self.assertIsNone(bonds.get_secret(1, 2, None))

        self.assertEqual(bonds.get_secret(2, 0, None), (k_other, b"other"))
        self.assertIsNone(bonds.get_secret(2, 1, None))

        self.assertTrue(bonds.set_secret(1, k1, None))
        self.assertIsNone(bonds.get_secret(1, 0, k1))
        self.assertEqual(bonds.get_secret(1, 0, None), (k2, b"val2"))
        self.assertIsNone(bonds.get_secret(1, 1, None))

    def test_missing_corrupt_or_non_object_file_loads_as_empty(self):
        # Missing bonds.json
        self.assertEqual(bonds.list_bonds(), [])
        self.assertEqual(bonds.count(), 0)

        # Corrupt JSON
        bonds._state = None
        Path(bonds.BOND_FILE).write_text("not json", encoding="utf-8")
        self.assertEqual(bonds.list_bonds(), [])
        self.assertEqual(bonds.count(), 0)

        # Valid JSON, but non-object ([])
        bonds._state = None
        Path(bonds.BOND_FILE).write_text("[]", encoding="utf-8")
        self.assertEqual(bonds.list_bonds(), [])
        self.assertEqual(bonds.count(), 0)

    def test_state_survives_reload(self):
        bonds.add("DE:AD:BE:EF:00:01", "Speaker", "audio")
        bonds.touch("de:ad:be:ef:00:01")
        bonds.set_secret(1, b"\xaa\xbb", b"\x11\x22\x33")

        self.assertTrue(Path(bonds.BOND_FILE).exists())
        raw = json.loads(Path(bonds.BOND_FILE).read_text(encoding="utf-8"))
        self.assertEqual(len(raw["bonds"]), 1)

        bonds._state = None

        self.assertTrue(bonds.is_paired("DE:AD:BE:EF:00:01"))
        self.assertEqual(bonds.count(), 1)
        self.assertEqual(bonds.list_bonds()[0]["name"], "Speaker")
        self.assertEqual(bonds.get_secret(1, 0, b"\xaa\xbb"), b"\x11\x22\x33")
        self.assertEqual(
            bonds.get_secret(1, 0, None), (b"\xaa\xbb", b"\x11\x22\x33")
        )
