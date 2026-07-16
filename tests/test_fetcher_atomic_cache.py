from __future__ import annotations

import gzip
import tempfile
import unittest
from pathlib import Path

from sbs_ingest.fetcher import fetch_state_to_cache


class FakeResponse:
    def __init__(self, chunks, *, status_code: int = 200, headers=None):
        self._chunks = chunks
        self.status_code = status_code
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def raise_for_status(self):
        return None

    def iter_bytes(self):
        yield from self._chunks


class FakeClient:
    def __init__(self, response):
        self.response = response

    def stream(self, *args, **kwargs):
        return self.response


class AtomicCacheWriteTests(unittest.TestCase):
    def test_success_replaces_cache_only_after_complete_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            raw_path = out_dir / "FL.json.gz"
            with gzip.open(raw_path, "wb") as existing:
                existing.write(b"old data")

            result = fetch_state_to_cache(
                client=FakeClient(FakeResponse([b"new ", b"data"])),
                state_code="FL",
                out_dir=out_dir,
                endpoint="https://example.test/search",
                timeout=5,
                user_agent="test",
                max_retries=0,
            )

            with gzip.open(raw_path, "rb") as cached:
                self.assertEqual(cached.read(), b"new data")
            self.assertEqual(result.content_length, 8)
            self.assertFalse((out_dir / ".FL.json.gz.tmp").exists())

    def test_failed_download_preserves_previous_cache(self):
        def interrupted_chunks():
            yield b"partial"
            raise OSError("connection interrupted")

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            raw_path = out_dir / "FL.json.gz"
            with gzip.open(raw_path, "wb") as existing:
                existing.write(b"known good cache")

            with self.assertRaises(RuntimeError):
                fetch_state_to_cache(
                    client=FakeClient(FakeResponse(interrupted_chunks())),
                    state_code="FL",
                    out_dir=out_dir,
                    endpoint="https://example.test/search",
                    timeout=5,
                    user_agent="test",
                    max_retries=0,
                )

            with gzip.open(raw_path, "rb") as cached:
                self.assertEqual(cached.read(), b"known good cache")
            self.assertFalse((out_dir / ".FL.json.gz.tmp").exists())


if __name__ == "__main__":
    unittest.main()
