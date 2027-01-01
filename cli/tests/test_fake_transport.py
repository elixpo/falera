"""Execution state across FakeTransport re-entry and resets."""

import unittest

from fake import FakeTransport


class FakeTransportStateTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeTransport()
        self.addCleanup(self.fake.cleanup)
        self.fake.open()
        self.fake.enter(soft_reset=False)
        self.fake.exec("marker = 12345")

    def assert_marker_preserved(self):
        self.assertEqual(self.fake.exec("print(marker)"), b"12345\n")

    def assert_marker_cleared(self):
        self.assertEqual(
            self.fake.exec("print('marker' in globals())"),
            b"False\n",
        )

    def test_reentry_without_reset_preserves_globals(self):
        self.fake.enter(soft_reset=False)
        self.assert_marker_preserved()

    def test_soft_reset_clears_globals(self):
        self.fake.enter(soft_reset=True)
        self.assert_marker_cleared()

    def test_restart_clears_globals(self):
        for mode in ("soft", "hard"):
            with self.subTest(mode=mode):
                self.fake.exec("marker = 12345")
                self.assert_marker_preserved()
                self.fake.restart(mode)
                self.fake.open()
                self.fake.enter(soft_reset=False)
                self.assert_marker_cleared()

    def test_restart_none_preserves_globals(self):
        self.fake.restart("none")
        self.fake.open()
        self.fake.enter(soft_reset=False)
        self.assert_marker_preserved()

    def test_close_and_reopen_preserves_globals(self):
        self.fake.close()
        self.fake.open()
        self.fake.enter(soft_reset=False)
        self.assert_marker_preserved()


if __name__ == "__main__":
    unittest.main()
