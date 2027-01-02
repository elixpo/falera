"""Host tests for the full-screen view's job helpers in oreo_cli.worker.

    python3 -m unittest discover -s cli/tests -p 'test_worker.py' -v
"""

import unittest

from helpers import FakeClock, badge_port
from oreo_cli.errors import Cancelled, LinkError, OreoError
from oreo_cli.worker import BadgeSession, Job, Sink, SinkUI, explain


class _FakeLink:
    def __init__(self):
        self.interrupts = 0

    def interrupt(self):
        self.interrupts += 1


class _FakeCtx:
    def __init__(self, link):
        self._link = link
        self.comports = lambda: [badge_port(device="/dev/ttyACM0")]

    def link(self, port):
        return self._link


class _RecordingSink(Sink):
    def __init__(self, answers=()):
        self.logs = []
        self.progress_calls = []
        self.statuses = []
        self.asks = []
        self._answers = iter(answers)

    def sink_log(self, renderable):
        self.logs.append(renderable)

    def sink_progress(self, label, done, total, unit):
        self.progress_calls.append((label, done, total, unit))

    def sink_status(self, message):
        self.statuses.append(message)

    def sink_ask(self, kind, prompt, default, job):
        self.asks.append((kind, prompt, default, job))
        return next(self._answers, None)


class JobTest(unittest.TestCase):
    def test_uncancellable_job_ignores_cancel_and_drops_interrupt(self):
        job = Job("update", cancellable=False, interrupt=True)
        self.assertFalse(job.interrupt)
        self.assertFalse(job.cancel())
        self.assertFalse(job.cancelled)
        job.check()

    def test_cancellable_job_raises_on_check_after_cancel(self):
        job = Job("sync", cancellable=True, interrupt=True)
        self.assertTrue(job.interrupt)
        self.assertTrue(job.cancel())
        self.assertTrue(job.cancelled)
        with self.assertRaises(Cancelled):
            job.check()


class BadgeSessionTest(unittest.TestCase):
    def _session(self):
        link = _FakeLink()
        session = BadgeSession(_FakeCtx(link))
        session.attach("/dev/ttyACM0")
        return session, link

    def test_run_skips_fn_when_cancelled_before_start(self):
        session, _ = self._session()
        job = Job("pre-cancelled")
        job.cancel()
        called = False

        def fn(badge):
            nonlocal called
            called = True

        with self.assertRaises(Cancelled):
            session.run(job, fn)
        self.assertFalse(called)
        self.assertFalse(job.started)
        self.assertIsNone(session.job)

    def test_run_sets_started_and_clears_job_even_on_error(self):
        session, _ = self._session()
        job = Job("boom")

        def fn(badge):
            self.assertIs(session.job, job)
            raise RuntimeError("kaboom")

        with self.assertRaises(RuntimeError):
            session.run(job, fn)
        self.assertTrue(job.started)
        self.assertIsNone(session.job)

    def test_cancel_without_job_and_interrupt_behaviour(self):
        session, link = self._session()
        self.assertIsNone(session.cancel())

        job_no_int = Job("soft", interrupt=False)
        session.job = job_no_int
        self.assertIs(session.cancel(), job_no_int)
        self.assertTrue(job_no_int.cancelled)
        self.assertEqual(link.interrupts, 0)

        job_int = Job("hard", interrupt=True)
        session.job = job_int
        self.assertIs(session.cancel(), job_int)
        self.assertTrue(job_int.cancelled)
        self.assertEqual(link.interrupts, 1)


class ExplainTest(unittest.TestCase):
    def test_known_and_unexpected_errors(self):
        self.assertEqual(
            explain(Cancelled("stopped: sync")),
            ("warn", "stopped: sync", None, None, False),
        )
        self.assertEqual(
            explain(KeyboardInterrupt()),
            ("warn", "stopped", None, None, False),
        )
        self.assertEqual(
            explain(LinkError("port gone", hint="replug")),
            ("error", "port gone", "replug", None, True),
        )
        self.assertEqual(
            explain(OreoError("bad manifest", hint="fix it")),
            ("error", "bad manifest", "fix it", None, False),
        )

        try:
            raise ValueError("unexpected")
        except ValueError as exc:
            level, msg, hint, detail, link_lost = explain(exc)
        self.assertEqual(level, "error")
        self.assertIn("ValueError: unexpected", msg)
        self.assertIn("bug in falera", hint)
        self.assertIn("Traceback (most recent call last):", detail)
        self.assertFalse(link_lost)


class SinkUITest(unittest.TestCase):
    def test_confirm_with_assume_yes_skips_sink_ask(self):
        sink = _RecordingSink()
        ui = SinkUI(sink, assume_yes=True)
        self.assertTrue(ui.confirm("Erase badge?"))
        self.assertEqual(sink.asks, [])

    def test_ask_raises_cancelled_when_sink_returns_none(self):
        sink = _RecordingSink(answers=[None])
        ui = SinkUI(sink)
        with self.assertRaises(Cancelled):
            ui.ask("GitHub user")

    def test_progress_throttles_with_clock_and_sends_final_none(self):
        sink = _RecordingSink()
        clock = FakeClock()
        ui = SinkUI(sink, clock=clock.monotonic)

        with ui.progress("Copying", total=100, unit="bytes") as update:
            clock.sleep(0.05)
            update(10)
            clock.sleep(0.10)
            update(40)
            clock.sleep(0.02)
            update(50)

        self.assertEqual(sink.progress_calls, [
            ("Copying", 0, 100, "bytes"),
            ("Copying", 40, 100, "bytes"),
            (None, 50, 100, "bytes"),
        ])
