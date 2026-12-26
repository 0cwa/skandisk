#!/usr/bin/env python3
"""Verify the exported Skandisk v2 dictionary, Anki deck, Piper audio, lessons, pronunciation, and translator."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "learner-site"
V2_JSON = SITE / "data" / "v2-dictionary.json"
V2_PRON = SITE / "data" / "v2-pronunciation.json"
V2_TRANS = SITE / "data" / "v2-translation.json"
V2_LESSONS = SITE / "lessons-v2.json"
V2_DOWNLOADS = SITE / "downloads" / "v2"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class V2DictionarySiteTests(unittest.TestCase):
    def test_v2_site_payload_and_downloads_are_complete_and_audited(self):
        self.assertTrue((SITE / "dictionary.html").is_file())
        self.assertTrue((SITE / "v2-dictionary.js").is_file())
        self.assertTrue((SITE / "v2-dictionary.css").is_file())
        self.assertTrue((SITE / "v2-translator.js").is_file())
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

        self.assertEqual(by_id["c_a39897d426"]["af"][0]["sl"]["past"], "gikk fra")
        self.assertTrue(any(c["k"] == "register" and c["sc"] == "accepted" and set(c["a"]) == {"en", "da", "sv", "no"}
                            for c in by_id["c_9a328c6cc2"]["cf"]))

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

    def test_v2_anki_deck_and_piper_audio_manifest(self):
        apkg_path = V2_DOWNLOADS / "skandisk-v2.apkg"
        manifest_path = V2_DOWNLOADS / "skandisk-v2-audio-manifest.json"
        readme_path = V2_DOWNLOADS / "README.txt"
        for p in (apkg_path, manifest_path, readme_path):
            self.assertTrue(p.is_file(), f"Missing v2 artifact: {p}")

        dictionary = json.loads(V2_JSON.read_text("utf-8"))
        entries = {e["id"]: e for e in dictionary["entries"]}
        manifest = json.loads(manifest_path.read_text("utf-8"))
        self.assertEqual(manifest["source_dictionary_sha256"], dictionary["source_dictionary_sha256"])
        self.assertEqual({e["id"]: e["ipa"] for e in manifest["entries"]},
                         {cid: e["af"][0]["ipa"] for cid, e in entries.items()})
        self.assertEqual(manifest["schema"], "skandisk_v2_audio_manifest_v1")
        self.assertEqual(manifest["apkg"]["apkg_sha256"], sha256_file(apkg_path))
        self.assertEqual(manifest["counts"]["concepts"], len(entries))
        self.assertEqual(manifest["counts"]["audio_clips"], len(entries))

        with zipfile.ZipFile(apkg_path) as zf:
            media_map = json.loads(zf.read("media"))
            self.assertEqual(len(media_map), len(entries))
            sample_mp3 = zf.read("0")
            self.assertGreater(len(sample_mp3), 500)
            with tempfile.NamedTemporaryFile(suffix=".anki2") as tmp:
                tmp.write(zf.read("collection.anki2"))
                tmp.flush()
                conn = sqlite3.connect(tmp.name)
                try:
                    self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone(), ("ok",))
                    self.assertEqual(conn.execute("SELECT count(*) FROM notes").fetchone()[0], len(entries))
                    self.assertEqual(conn.execute("SELECT count(*) FROM cards").fetchone()[0], len(entries))
                finally:
                    conn.close()

    def test_v2_lessons_pronunciation_and_translation_bundles(self):
        lessons_doc = json.loads(V2_LESSONS.read_text("utf-8"))
        self.assertEqual(lessons_doc["schema"], "skandisk_v2_lessons_1")
        self.assertEqual(lessons_doc["edition"], "skandisk-v2")
        self.assertEqual(len(lessons_doc["lessons"]), 14)
        for lesson in lessons_doc["lessons"]:
            self.assertTrue(lesson["rules"])
            self.assertTrue(lesson["examples"])
            quiz = lesson["quiz"]
            self.assertGreaterEqual(quiz["answer"], 0)
            self.assertLess(quiz["answer"], len(quiz["options"]))

        pron = json.loads(V2_PRON.read_text("utf-8"))
        self.assertEqual(pron["schema"], "skandisk_v2_pronunciation_guide_v1")
        self.assertGreaterEqual(len(pron["categories"]), 30)
        self.assertGreaterEqual(len(pron["rules"]), 5)

        trans = json.loads(V2_TRANS.read_text("utf-8"))
        self.assertEqual(trans["schema"], "skandisk_v2_translation_v1")
        dictionary = json.loads(V2_JSON.read_text("utf-8"))
        self.assertEqual(trans["source_commit"], dictionary["source_commit"])
        for bundle in (pron, trans):
            self.assertEqual(bundle["source_dictionary_sha256"], dictionary["source_dictionary_sha256"])
        self.assertEqual(len(trans["concepts"]), len(dictionary["entries"]))
        for lang, supine, greeting in (("sv", "fortsatt", "grattis"), ("da", "fortsat", "tillykke"),
                                       ("nb", "fortsatt", "gratulerer")):
            for source, target, slot in (("fortsatte", "fortsatte", "past"), (supine, "fortsatt", "supine"),
                                         (greeting, "gratulerer", "base")):
                options = trans["maps"][lang][source]
                self.assertIn((target, slot), [(row[0], row[2]) for row in options], (lang, source))
        for lang in ("sv", "da", "nb", "en"):
            self.assertGreater(len(trans["maps"][lang]), 3000)


if __name__ == "__main__":
    unittest.main()
