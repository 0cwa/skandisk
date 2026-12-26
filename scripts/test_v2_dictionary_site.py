#!/usr/bin/env python3
"""Verify the exported Skandisk v2 dictionary site data, downloads, and audit gate."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "learner-site"
V2_JSON = SITE / "data" / "v2-dictionary.json"
V2_DOWNLOADS = SITE / "downloads" / "v2"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class V2DictionarySiteTests(unittest.TestCase):
    def test_v2_site_payload_and_downloads_are_complete_and_audited(self):
        self.assertTrue((SITE / "dictionary.html").is_file())
        self.assertTrue((SITE / "v2-dictionary.js").is_file())
        self.assertTrue((SITE / "v2-dictionary.css").is_file())
        self.assertTrue(V2_JSON.is_file())

        payload = json.loads(V2_JSON.read_text("utf-8"))
        self.assertEqual(payload["schema"], "skandisk_v2_site_dictionary_v1")
        summary = payload["summary"]
        audit = summary["audit"]
        self.assertTrue(audit["independent"])
        self.assertTrue(audit["passed"])
        self.assertEqual(audit["stale_rows"], [])
        self.assertLessEqual(audit["error_rate"], audit["limit"])

        entries = payload["entries"]
        self.assertEqual(len(entries), summary["concepts"])
        self.assertGreaterEqual(len(entries), 3200)
        self.assertEqual(summary["morphology"]["null_cells"], 0)
        self.assertEqual(summary["ipa"]["null"], 0)
        self.assertEqual(summary["evidence"]["human_validated"], False)

        by_id = {e["id"]: e for e in entries}
        self.assertEqual(by_id["c_f727516668"]["f"], "køre")
        self.assertEqual(by_id["c_f727516668"]["o"], "köre")
        self.assertEqual(by_id["c_f727516668"]["af"][0]["ipa"], "ˈkjøː.rə")
        self.assertEqual(by_id["c_25d5d5bcac"]["f"], "gift")
        self.assertTrue(any("en" in c["a"] for c in by_id["c_25d5d5bcac"].get("cf", [])))

        gz_path = V2_DOWNLOADS / "skandisk-v2-dictionary.jsonl.gz"
        tsv_path = V2_DOWNLOADS / "skandisk-v2-dictionary.tsv"
        conflicts_path = V2_DOWNLOADS / "skandisk-v2-conflicts.json"
        summary_path = V2_DOWNLOADS / "skandisk-v2-summary.json"
        for p in (gz_path, tsv_path, conflicts_path, summary_path):
            self.assertTrue(p.is_file(), f"Missing v2 download: {p}")
            self.assertLess(p.stat().st_size, 5_000_000, p.name)

        self.assertEqual(payload["source_dictionary_sha256"], sha256_file(gz_path))
        gz_rows = [json.loads(l) for l in gzip.decompress(gz_path.read_bytes()).decode("utf-8").splitlines() if l.strip()]
        self.assertEqual(len(gz_rows), len(entries))
        tsv_lines = tsv_path.read_text("utf-8").splitlines()
        self.assertEqual(len(tsv_lines), len(entries) + 1)
        conflicts = json.loads(conflicts_path.read_text("utf-8"))
        self.assertEqual(set(conflicts["by_audience"]), {"en", "da", "sv", "no"})
        disk_summary = json.loads(summary_path.read_text("utf-8"))
        self.assertEqual(disk_summary["audit"], audit)


if __name__ == "__main__":
    unittest.main()
