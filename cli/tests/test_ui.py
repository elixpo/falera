import sys
from pathlib import Path

# Add the 'cli' directory to sys.path so we can import oreo_cli
cli_dir = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(cli_dir))

import unittest
from oreo_cli.ui import human

class TestHumanFormatting(unittest.TestCase):
    def test_human_byte_formatting(self):
        self.assertEqual(human(None), "?")
        self.assertEqual(human(0), "0 B")
        self.assertEqual(human(1023), "1023 B")
        self.assertEqual(human(1024), "1.0 KiB")
        self.assertEqual(human(1048576), "1.0 MiB")
        self.assertEqual(human(1024), "1.0 KiB")
        self.assertEqual(human(1048576), "1.0 MiB")
