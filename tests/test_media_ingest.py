"""Hardware-free tests for tools/media_ingest.py.

    python3 -m unittest discover -s tests -p 'test_media_ingest.py' -v
"""

import importlib.util
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(relative_path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


media_ingest = load("tools/media_ingest.py", "media_ingest_under_test")


def _make_image(width=2, height=2, payload=None):
    raw = b"\x00" * (width * height * 2)
    packed = zlib.compress(raw) if payload is None else payload
    return b"R5Z\x01" + struct.pack("<HHI", width, height, len(raw)) + packed


def _make_document(text=b"hello falera", payload=None):
    packed = zlib.compress(text) if payload is None else payload
    return b"ODZ\x01" + struct.pack("<I", len(text)) + packed


def _make_video(width=2, height=2, fps=10, frames=1, payload=None):
    raw = b"\x00" * (width * height * 2)
    packed = zlib.compress(raw) if payload is None else payload
    out = bytearray(b"RV5\x06" + struct.pack("<HHBBH", width, height, fps, 0, frames))
    for _ in range(frames):
        out += struct.pack("<I", len(packed)) + packed
    return bytes(out)


class SafeStemTest(unittest.TestCase):
    def test_sanitizes_truncates_and_falls_back(self):
        self.assertEqual(media_ingest.safe_stem(Path("my_photo.jpg")), "my_photo")
        self.assertEqual(media_ingest.safe_stem(Path(" --hello world!--.png")), "hello-world")
        self.assertEqual(media_ingest.safe_stem(Path("a" * 60 + ".mp4")), "a" * 48)
        self.assertEqual(media_ingest.safe_stem(Path("...---.txt")), "media")


class DetectTest(unittest.TestCase):
    def test_detects_supported_extensions(self):
        self.assertEqual(media_ingest.detect(Path("photo.PNG")), "image")
        self.assertEqual(media_ingest.detect(Path("clip.mp4")), "video")
        self.assertEqual(media_ingest.detect(Path("notes.md")), "document")

    def test_forced_kind_overrides_extension(self):
        self.assertEqual(media_ingest.detect(Path("blob.bin"), forced="video"), "video")

    def test_unsupported_extension_raises_system_exit(self):
        with self.assertRaises(SystemExit) as ctx:
            media_ingest.detect(Path("archive.zip"))
        self.assertIn("unsupported input type: .zip", str(ctx.exception))


class ValidateTest(unittest.TestCase):
    def test_valid_artifacts_return_byte_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            cases = [
                ("ok.r5z", "image", _make_image()),
                ("ok.odz", "document", _make_document()),
                ("ok.rv5", "video", _make_video(frames=2)),
            ]
            for name, kind, data in cases:
                path = Path(tmp) / name
                path.write_bytes(data)
                with self.subTest(kind=kind):
                    self.assertEqual(media_ingest.validate(path, kind), len(data))

    def test_corrupt_payload_raises_system_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            cases = [
                ("bad.r5z", "image", _make_image(payload=b"not-zlib-data")),
                ("bad.odz", "document", _make_document(payload=b"not-zlib-data")),
                ("bad.rv5", "video", _make_video(payload=b"not-zlib-data")),
            ]
            for name, kind, data in cases:
                path = Path(tmp) / name
                path.write_bytes(data)
                with self.subTest(kind=kind):
                    with self.assertRaises(SystemExit) as ctx:
                        media_ingest.validate(path, kind)
                    self.assertIn("converted %s is corrupt:" % kind, str(ctx.exception))

    def test_invalid_headers_raise_system_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            cases = [
                ("hdr.r5z", "image", b"BAD!" + b"\x00" * 8),
                ("hdr.odz", "document", b"BAD!\x00\x00\x00\x00"),
                ("hdr.rv5", "video", b"BAD!" + b"\x00" * 8),
            ]
            for name, kind, data in cases:
                path = Path(tmp) / name
                path.write_bytes(data)
                with self.subTest(kind=kind):
                    with self.assertRaises(SystemExit):
                        media_ingest.validate(path, kind)
