#!/usr/bin/env python3
"""Verify the exported Skandisk v2 dictionary, Anki deck, Piper audio, lessons, pronunciation, and translator."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import export_v2_site_data
import export_v2_translation
import build_v2_anki_and_audio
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
                    guids = {row[0] for row in conn.execute("SELECT guid FROM notes").fetchall()}
                    self.assertEqual(guids, {f"skandisk-v2-{cid}" for cid in entries})
                finally:
                    conn.close()

        for page in ("index.html", "dictionary.html", "translation.html"):
            self.assertIn("data-asset-version=", (SITE / page).read_text("utf-8"), page)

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

    def test_compact_entry_preserves_aliases_and_export_maps_canonical_ids(self):
        sample_entry = {
            "id": "c_canon_1",
            "release_rank": 1,
            "band": 1,
            "pos": "N",
            "meaning_en": "house",
            "primary_form": "hus",
            "label": "shared",
            "orthographies": {"a_o": "hus"},
            "aliases": ["c_alias_1", "c_alias_2"],
            "accepted_forms": [{
                "form": "hus",
                "project_ipa": "ˈhʉːs",
                "orthographies": {"a_o": "hus"},
                "morphology": {"class": "n_neuter", "slots": {"sg_ind": "hus"}},
            }],
            "native_equivalents": {"sv": ["hus"], "da": ["hus"], "nb": ["hus"]},
            "sense_evidence": {"sv": [], "da": [], "nb": []},
        }
        compact = export_v2_site_data.compact_entry(sample_entry)
        self.assertEqual(compact["al"], ["c_alias_1", "c_alias_2"])

        no_alias_entry = dict(sample_entry)
        del no_alias_entry["aliases"]
        self.assertNotIn("al", export_v2_site_data.compact_entry(no_alias_entry))

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            release_dir = base / "release"
            data_dir = base / "data"
            release_dir.mkdir()
            data_dir.mkdir()
            (release_dir / "dictionary.jsonl.gz").write_bytes(
                gzip.compress((json.dumps(sample_entry) + "\n").encode("utf-8"))
            )
            (release_dir / "conflicts.json").write_text("{}", encoding="utf-8")
            (release_dir / "summary.json").write_text(json.dumps({
                "concepts": 1,
                "accepted_forms": 1,
                "concepts_with_several_forms": 0,
                "labels": {"shared": 1},
                "morphology": {"cells": 1, "null_cells": 0},
                "ipa": {"forms": 1, "null": 0, "outside_inventory": 0},
                "coverage": {"top_100": {"concepts": {"found": 1, "of": 1, "rate": 1.0}}},
                "conflicts": {"entries_with_conflicts": 0},
                "audit": {
                    "auditor": "Claude Opus 5.6 (independent blind review, Round 11)",
                    "independent": True,
                    "round": 11,
                    "rows": 200,
                    "error_rows": 9,
                    "error_rate": 0.045,
                    "limit": 0.05,
                    "passed": True,
                    "stale_rows": [],
                },
                "evidence": {"human_validated": False},
            }), encoding="utf-8")
            (data_dir / "release_audit.json").write_text(json.dumps({
                "round": 11,
                "auditor": "Claude Opus 5.6 (independent blind review, Round 11)",
                "method": "Hash draw release-11",
                "borderline_not_counted": [{"id": "c_x"}],
            }), encoding="utf-8")

            orig_data_out = export_v2_site_data.DATA_OUT
            orig_downloads = export_v2_site_data.DOWNLOADS_DIR
            try:
                export_v2_site_data.DATA_OUT = base / "out" / "v2-dictionary.json"
                export_v2_site_data.DOWNLOADS_DIR = base / "out" / "downloads"
                export_v2_site_data.export(release_dir, "deadbeef")
                exported = json.loads(export_v2_site_data.DATA_OUT.read_text("utf-8"))
            finally:
                export_v2_site_data.DATA_OUT = orig_data_out
                export_v2_site_data.DOWNLOADS_DIR = orig_downloads

            self.assertEqual(exported["aliases"], {"c_alias_1": "c_canon_1", "c_alias_2": "c_canon_1"})
            self.assertEqual(exported["source_concept_ids"], 3)
            self.assertEqual(exported["audit_details"], {
                "recheck": False,
                "borderline_count": 1,
                "method": "Hash draw release-11",
            })

    def test_export_preserves_initial_review_and_previous_rechecks_verbatim(self):
        sample_entry = {
            "id": "c_canon_1",
            "release_rank": 1,
            "band": 1,
            "pos": "N",
            "meaning_en": "house",
            "primary_form": "hus",
            "label": "shared",
            "orthographies": {"a_o": "hus"},
            "accepted_forms": [{
                "form": "hus",
                "project_ipa": "ˈhʉːs",
                "orthographies": {"a_o": "hus"},
                "morphology": {"class": "n_neuter", "slots": {"sg_ind": "hus"}},
            }],
            "native_equivalents": {"sv": ["hus"], "da": ["hus"], "nb": ["hus"]},
            "sense_evidence": {"sv": [], "da": [], "nb": []},
        }
        audit_payload = {
            "auditor": "GPT-6.2 Sol (independent blind recheck of Round 12)",
            "independent": True,
            "round": 12,
            "initial_review": {
                "rows": 200,
                "error_rows": 22,
                "error_rate": 0.11,
                "passed": False,
                "same_sample": True,
            },
            "previous_rechecks": [
                {"rows": 200, "error_rows": 13, "error_rate": 0.065, "passed": False},
            ],
            "rows": 200,
            "error_rows": 6,
            "error_rate": 0.03,
            "limit": 0.05,
            "passed": True,
            "stale_rows": [],
            "errors_by_criterion": {"sense": 3, "form": 2, "ipa": 1},
        }
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            release_dir = base / "release"
            data_dir = base / "data"
            release_dir.mkdir()
            data_dir.mkdir()
            (release_dir / "dictionary.jsonl.gz").write_bytes(
                gzip.compress((json.dumps(sample_entry) + "\n").encode("utf-8"))
            )
            (release_dir / "conflicts.json").write_text("{}", encoding="utf-8")
            (release_dir / "summary.json").write_text(json.dumps({
                "concepts": 1,
                "accepted_forms": 1,
                "concepts_with_several_forms": 0,
                "labels": {"shared": 1},
                "morphology": {"cells": 1, "null_cells": 0},
                "ipa": {"forms": 1, "null": 0, "outside_inventory": 0},
                "coverage": {"top_100": {"concepts": {"found": 1, "of": 1, "rate": 1.0}}},
                "conflicts": {"entries_with_conflicts": 0},
                "audit": audit_payload,
                "evidence": {"human_validated": False},
            }), encoding="utf-8")
            (data_dir / "release_audit.json").write_text(json.dumps({
                "round": 12,
                "auditor": "GPT-6.2 Sol (independent blind recheck of Round 12)",
                "method": "Hash draw release-12",
                "borderline_not_counted": [],
            }), encoding="utf-8")

            orig_data_out = export_v2_site_data.DATA_OUT
            orig_downloads = export_v2_site_data.DOWNLOADS_DIR
            try:
                export_v2_site_data.DATA_OUT = base / "out" / "v2-dictionary.json"
                export_v2_site_data.DOWNLOADS_DIR = base / "out" / "downloads"
                export_v2_site_data.export(release_dir, "cafebabe")
                exported = json.loads(export_v2_site_data.DATA_OUT.read_text("utf-8"))
                summary_out = json.loads((export_v2_site_data.DOWNLOADS_DIR / "skandisk-v2-summary.json").read_text("utf-8"))
            finally:
                export_v2_site_data.DATA_OUT = orig_data_out
                export_v2_site_data.DOWNLOADS_DIR = orig_downloads

            self.assertEqual(exported["summary"]["audit"], audit_payload)
            self.assertEqual(summary_out["audit"], audit_payload)
            self.assertTrue(exported["audit_details"]["recheck"])

    def test_write_readme_branches_fresh_blind_review_vs_round8_recheck(self):
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            apkg_info = {"notes": 3208, "media_files": 3208}

            fresh_path = tmp / "README-fresh.txt"
            fresh_summary = {
                "concepts": 3208,
                "audit": {
                    "auditor": "Claude Opus 5.6 (independent blind review, Round 11)",
                    "round": 11,
                    "rows": 200,
                    "error_rows": 9,
                    "error_rate": 0.045,
                    "limit": 0.05,
                    "errors_by_criterion": {"sense": 5, "form": 2, "ipa": 2},
                },
            }
            build_v2_anki_and_audio.write_readme(
                fresh_path,
                fresh_summary,
                apkg_info,
                123456,
                aliases={"c_a1": "c_c1", "c_a2": "c_c2"},
                audit_details={"recheck": False, "borderline_count": 21},
            )
            fresh_text = fresh_path.read_text("utf-8")
            self.assertIn("Round 11 independent blind review", fresh_text)
            self.assertIn("9/200 = 4.5%", fresh_text)
            self.assertIn("sense: 5, form: 2, ipa: 2", fresh_text)
            self.assertIn("21 borderline notes", fresh_text)
            self.assertIn("3,210 source concept IDs via 2 merged aliases", fresh_text)
            self.assertNotIn("16 of 200", fresh_text)
            self.assertNotIn("15 of 200", fresh_text)

            r8_path = tmp / "README-r8.txt"
            r8_summary = {
                "concepts": 3226,
                "audit": {
                    "auditor": "Claude Opus 5.6 (independent blind recheck of Round 8)",
                    "round": 8,
                    "initial_review": {
                        "rows": 200,
                        "error_rows": 16,
                        "error_rate": 0.08,
                        "passed": False,
                        "same_sample": True,
                        "first_recheck_error_rows": 15,
                    },
                    "rows": 200,
                    "error_rows": 5,
                    "error_rate": 0.025,
                    "limit": 0.05,
                },
            }
            build_v2_anki_and_audio.write_readme(
                r8_path,
                r8_summary,
                {"notes": 3226, "media_files": 3226},
                123456,
                audit_details={"recheck": True, "borderline_count": 0},
            )
            r8_text = r8_path.read_text("utf-8")
            self.assertIn("Round 8 independent blind recheck (5/200 = 2.5%)", r8_text)
            self.assertIn("16 of 200", r8_text)
            self.assertIn("15 of 200", r8_text)
            self.assertIn("1st recheck found 15 of 200 rows (7.5%)", r8_text)
            self.assertIn("16/200 = 8.0% -> 15/200 = 7.5% -> 5/200 = 2.5%", r8_text)
            self.assertIn("same sample", r8_text)

            r12_path = tmp / "README-r12.txt"
            r12_summary = {
                "concepts": 3220,
                "audit": {
                    "auditor": "GPT-6.2 Sol (independent blind recheck of Round 12)",
                    "round": 12,
                    "initial_review": {
                        "rows": 200,
                        "error_rows": 22,
                        "error_rate": 0.11,
                        "passed": False,
                        "same_sample": True,
                    },
                    "previous_rechecks": [
                        {"rows": 200, "error_rows": 13, "error_rate": 0.065, "passed": False},
                    ],
                    "rows": 200,
                    "error_rows": 6,
                    "error_rate": 0.03,
                    "limit": 0.05,
                    "errors_by_criterion": {"sense": 3, "form": 2, "ipa": 1},
                },
            }
            build_v2_anki_and_audio.write_readme(
                r12_path,
                r12_summary,
                {"notes": 3220, "media_files": 3220},
                123456,
                audit_details={"recheck": True, "borderline_count": 0},
            )
            r12_text = r12_path.read_text("utf-8")
            self.assertIn("Round 12 independent blind recheck (6/200 = 3.0%)", r12_text)
            self.assertIn("22 of 200 rows (11.0%)", r12_text)
            self.assertIn("1st recheck found 13 of 200 rows (6.5%)", r12_text)
            self.assertIn("6 of 200 rows (3.0%)", r12_text)
            self.assertIn("22/200 = 11.0% -> 13/200 = 6.5% -> 6/200 = 3.0%", r12_text)
            self.assertLess(r12_text.index("22 of 200"), r12_text.index("13 of 200"))
            self.assertLess(r12_text.index("13 of 200"), r12_text.index("6 of 200"))
            self.assertIn("same sample", r12_text)
            self.assertIn("residual issues in that sample only", r12_text)
            self.assertIn("not fresh validation", r12_text)
            self.assertNotIn("15 of 200", r12_text)
            self.assertNotIn("fresh independent blind review", r12_text)

            r12_multi_path = tmp / "README-r12-multi.txt"
            r12_multi_summary = {
                "concepts": 3220,
                "audit": {
                    "auditor": "GPT-6.2 Sol (independent blind recheck of Round 12)",
                    "round": 12,
                    "initial_review": {
                        "rows": 200,
                        "error_rows": 22,
                        "error_rate": 0.11,
                        "passed": False,
                        "same_sample": True,
                    },
                    "previous_rechecks": [
                        {"rows": 200, "error_rows": 13, "error_rate": 0.065, "passed": False},
                        {"rows": 200, "error_rows": 11, "error_rate": 0.055, "passed": False},
                    ],
                    "rows": 200,
                    "error_rows": 4,
                    "error_rate": 0.02,
                    "limit": 0.05,
                },
            }
            build_v2_anki_and_audio.write_readme(
                r12_multi_path,
                r12_multi_summary,
                {"notes": 3220, "media_files": 3220},
                123456,
                audit_details={"recheck": True, "borderline_count": 0},
            )
            r12_multi_text = r12_multi_path.read_text("utf-8")
            self.assertIn("1st recheck found 13 of 200 rows (6.5%)", r12_multi_text)
            self.assertIn("2nd recheck found 11 of 200 rows (5.5%)", r12_multi_text)
            self.assertIn("22/200 = 11.0% -> 13/200 = 6.5% -> 11/200 = 5.5% -> 4/200 = 2.0%", r12_multi_text)

            r12_empty_path = tmp / "README-r12-empty.txt"
            r12_empty_summary = {
                "concepts": 3220,
                "audit": {
                    "auditor": "GPT-6.2 Sol (independent blind recheck of Round 12)",
                    "round": 12,
                    "initial_review": {
                        "rows": 200,
                        "error_rows": 22,
                        "error_rate": 0.11,
                        "passed": False,
                        "same_sample": True,
                        "first_recheck_error_rows": 99,
                    },
                    "previous_rechecks": [],
                    "rows": 200,
                    "error_rows": 5,
                    "error_rate": 0.025,
                    "limit": 0.05,
                },
            }
            build_v2_anki_and_audio.write_readme(
                r12_empty_path,
                r12_empty_summary,
                {"notes": 3220, "media_files": 3220},
                123456,
                audit_details={"recheck": True, "borderline_count": 0},
            )
            r12_empty_text = r12_empty_path.read_text("utf-8")
            self.assertIn("22/200 = 11.0% -> 5/200 = 2.5%", r12_empty_text)
            self.assertNotIn("1st recheck", r12_empty_text)
            self.assertNotIn("99 of 200", r12_empty_text)

    def test_v2_dictionary_js_alias_lookup_and_top100_rate_handling(self):
        self.assertIsNotNone(shutil.which("node"))
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function makeEl(id = '') {
  return {
    id,
    innerHTML: '',
    textContent: '',
    value: '',
    checked: false,
    open: false,
    dataset: {},
    attrs: {},
    listeners: {},
    addEventListener(k, fn) { (this.listeners[k] ??= []).push(fn); },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k]; },
    querySelectorAll() { return []; },
    showModal() { this.open = true; },
    close() { this.open = false; },
    getBoundingClientRect() { return { left: 0, right: 100, top: 0, bottom: 100 }; },
  };
}

const byElId = {
  'v2-main': makeEl('v2-main'),
  'v2-dialog': makeEl('v2-dialog'),
  'v2-dialog-content': makeEl('v2-dialog-content'),
  'v2-results': makeEl('v2-results'),
  'v2-close': makeEl('v2-close'),
  'v2-ortho-ae': makeEl('v2-ortho-ae'),
  'v2-ortho-ao': makeEl('v2-ortho-ao'),
  'v2-speaker': makeEl('v2-speaker'),
  'v2-conflicts-only': makeEl('v2-conflicts-only'),
  'v2-search': makeEl('v2-search'),
  'v2-pos': makeEl('v2-pos'),
  'v2-band': makeEl('v2-band'),
  'v2-label': makeEl('v2-label'),
};

const samplePayload = {
  schema: 'skandisk_v2_site_dictionary_v1',
  source_dictionary_sha256: 'abcdef1234567890',
  source_concept_ids: 2,
  aliases: { c_alias_hus: 'c_canon_hus' },
  audit_details: { recheck: false, borderline_count: 21, method: 'Hash draw' },
  summary: {
    concepts: 3208,
    accepted_forms: 3350,
    labels: { shared: 2900 },
    morphology: { cells: 24000, null_cells: 0 },
    ipa: { forms: 3350, null: 0 },
    coverage: { top_100: { concepts: { found: 98, of: 100, rate: 0.98 } } },
    conflicts: { entries_with_conflicts: 400 },
    audit: { auditor: 'Claude Opus 5.6 (independent blind review, Round 11)', round: 11, rows: 200, error_rows: 9, error_rate: 0.045, limit: 0.05 },
  },
  entries: [{
    id: 'c_canon_hus', r: 1, b: 1, p: 'N', m: 'house', f: 'hus', l: 'shared',
    al: ['c_alias_hus'],
    af: [{ f: 'hus', ipa: 'hʉːs', cl: 'n', sl: { sg_ind: 'hus' } }],
    ne: { sv: ['hus'], da: ['hus'], nb: ['hus'] },
    se: { sv: ['hus'], da: ['hus'], nb: ['hus'] },
  }],
};

const doc = {
  documentElement: { dataset: { assetVersion: 'v2-20261226' } },
  getElementById: id => byElId[id] || makeEl(id),
  addEventListener() {},
};

const loc = require('./learner-site/localization.js');
assert.equal(loc.assetUrl('./data/v2-dictionary.json', 'v2-test'), './data/v2-dictionary.json?v=v2-test');
assert.equal(loc.assetUrl('./dictionary.html?id=1#c_x', 'v2-test'), './dictionary.html?id=1&v=v2-test#c_x');
assert.equal(loc.assetUrl('https://example.com/a.json', 'v2-test'), 'https://example.com/a.json');

let fetchedUrl = '';
const ctx = {
  window: { UscanLocalization: loc, addEventListener() {} },
  document: doc,
  location: { search: '?id=c_alias_hus', hash: '' },
  fetch: async url => { fetchedUrl = url; return { ok: true, json: async () => samplePayload }; },
  Audio: function() { return { play: async () => {}, pause: () => {} }; },
  addEventListener() {},
  URLSearchParams,
  Promise,
  Map,
  Set,
  Number,
  String,
  Object,
  Array,
  Math,
  encodeURIComponent,
};
ctx.globalThis = ctx;

vm.runInNewContext(fs.readFileSync('./learner-site/v2-dictionary.js', 'utf8'), ctx);
setImmediate(() => {
  assert.equal(fetchedUrl, './data/v2-dictionary.json?v=v2-20261226');
  assert.ok(byElId['v2-main'].innerHTML.includes('98%'), 'top_100 rate should render 98%');
  assert.ok(!byElId['v2-main'].innerHTML.includes('NaN'), 'must not render NaN');
  assert.ok(byElId['v2-main'].innerHTML.includes('1,501–3,208'), 'Band 4 max should be dynamic');
  assert.ok(byElId['v2-main'].innerHTML.includes('Round 11 independent blind review'), 'fresh review wording');
  assert.ok(byElId['v2-dialog'].open, 'alias deep link should open canonical modal');
  assert.equal(byElId['v2-dialog'].dataset.entryId, 'c_canon_hus');
  assert.ok(byElId['v2-dialog-content'].innerHTML.includes('c_alias_hus'), 'modal should display merged alias');
  byElId['v2-dialog'].close();
  ctx.location.search = '';
  ctx.location.hash = '#c_alias_hus';
  const hashListeners = [];
  ctx.window.addEventListener = (k, fn) => { if (k === 'hashchange') hashListeners.push(fn); };
  vm.runInNewContext(fs.readFileSync('./learner-site/v2-dictionary.js', 'utf8'), ctx);
  setImmediate(() => {
    assert.ok(byElId['v2-dialog'].open, 'hash alias deep link should open canonical modal');
    assert.equal(byElId['v2-dialog'].dataset.entryId, 'c_canon_hus');
  });
});
"""
        result = subprocess.run(["node", "-e", script], cwd=ROOT, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_non_gradable_singular_only_and_cor_witness_export_and_anki_formatting(self):
        adj_entry = {
            "id": "c_ng_1",
            "release_rank": 10,
            "band": 1,
            "pos": "A",
            "meaning_en": "first",
            "primary_form": "første",
            "label": "shared",
            "orthographies": {"a_o": "første"},
            "accepted_forms": [{
                "form": "første",
                "project_ipa": "ˈfœr.stə",
                "orthographies": {"a_o": "første"},
                "morphology": {
                    "class": "non_gradable",
                    "slots": {
                        "common": "første",
                        "neuter": "første",
                        "plural": "første",
                        "definite": "første",
                    },
                },
            }],
            "native_equivalents": {"sv": ["första"], "da": ["første"], "nb": ["første"]},
            "sense_evidence": {
                "sv": [{"word": "första", "sense_id": "första..1", "partial": False}],
                "da": [{
                    "word": "første",
                    "sense_id": "COR.31004",
                    "partial": True,
                    "usage_examples": ["sense-21081997", "sense-21027229"],
                }],
                "nb": [{"word": "første", "sense_id": "18890:1", "partial": False}],
            },
        }
        noun_entry = {
            "id": "c_so_1",
            "release_rank": 11,
            "band": 1,
            "pos": "N",
            "meaning_en": "north",
            "primary_form": "nord",
            "label": "shared",
            "orthographies": {"a_o": "nord"},
            "accepted_forms": [{
                "form": "nord",
                "project_ipa": "ˈnuːr",
                "orthographies": {"a_o": "nord"},
                "morphology": {
                    "class": "singular_only",
                    "slots": {
                        "sg_ind": "nord",
                        "sg_def": "nordet",
                        "gen_sg_ind": "nords",
                        "gen_sg_def": "nordets",
                    },
                },
            }],
            "native_equivalents": {"sv": ["nord"], "da": ["nord"], "nb": ["nord"]},
            "sense_evidence": {
                "sv": [{"word": "nord", "sense_id": "nord..1", "partial": False}],
                "da": [{"word": "nord", "sense_id": "sense-21000480-i1", "partial": False}],
                "nb": [{"word": "nord", "sense_id": "40944:1", "partial": False}],
            },
        }

        c_adj = export_v2_site_data.compact_entry(adj_entry)
        self.assertEqual(c_adj["af"][0]["cl"], "non_gradable")
        self.assertEqual(set(c_adj["af"][0]["sl"]), {"common", "neuter", "plural", "definite"})
        self.assertEqual(c_adj["se"]["da"], [{
            "w": "første",
            "id": "COR.31004",
            "pt": True,
            "ex": ["sense-21081997", "sense-21027229"],
            "cor": True,
        }])

        c_noun = export_v2_site_data.compact_entry(noun_entry)
        self.assertEqual(c_noun["af"][0]["cl"], "singular_only")
        self.assertEqual(set(c_noun["af"][0]["sl"]), {"sg_ind", "sg_def", "gen_sg_ind", "gen_sg_def"})
        self.assertEqual(c_noun["se"]["da"], ["nord (sense-21000480-i1)"])

        inf_adj = build_v2_anki_and_audio.format_inflections(c_adj)
        self.assertIn("Positive forms only (non-gradable)", inf_adj)
        self.assertNotIn("Comparative", inf_adj)
        self.assertNotIn("Superlative", inf_adj)

        inf_noun = build_v2_anki_and_audio.format_inflections(c_noun)
        self.assertIn("Singular only", inf_noun)
        self.assertNotIn("Pl. indef.", inf_noun)
        self.assertNotIn("Pl. def.", inf_noun)

        senses_adj = build_v2_anki_and_audio.format_senses(c_adj)
        self.assertIn("COR.31004", senses_adj)
        self.assertIn("COR lemma reference", senses_adj)
        self.assertIn("partial", senses_adj)
        self.assertIn("usage examples: sense-21081997, sense-21027229", senses_adj)

        senses_noun = build_v2_anki_and_audio.format_senses(c_noun)
        self.assertIn("nord (sense-21000480-i1)", senses_noun)

        legacy_cor_senses = build_v2_anki_and_audio.format_senses({"se": {"sv": [], "da": ["og (COR.00099)"], "nb": []}})
        self.assertIn("COR.00099", legacy_cor_senses)
        self.assertIn("COR lemma reference", legacy_cor_senses)

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            release_dir = base / "v2" / "release"
            release_dir.mkdir(parents=True)
            (release_dir / "dictionary.jsonl.gz").write_bytes(
                gzip.compress(("\n".join(json.dumps(e) for e in (adj_entry, noun_entry)) + "\n").encode("utf-8"))
            )
            (release_dir / "summary.json").write_text(json.dumps({
                "concepts": 2,
                "audit": {"independent": True, "passed": True, "stale_rows": []},
            }), encoding="utf-8")

            orig_out = export_v2_translation.OUT
            orig_root = export_v2_translation.ROOT
            orig_index = export_v2_translation.index_native_lexicons
            try:
                export_v2_translation.ROOT = base
                export_v2_translation.OUT = base / "v2-translation.json"
                export_v2_translation.index_native_lexicons = lambda _dir: {
                    "sv": {
                        ("första", "A"): [{"common": ["första"], "comp": ["förstare"]}],
                        ("nord", "N"): [{"sg_ind": ["nord"], "sg_def": ["norden"], "pl_ind": ["norder"]}],
                    },
                    "da": {
                        ("første", "A"): [{"common": ["første"]}],
                        ("nord", "N"): [{"sg_ind": ["nord"], "sg_def": ["nordet"]}],
                    },
                    "nb": {
                        ("første", "A"): [{"common": ["første"]}],
                        ("nord", "N"): [{"sg_ind": ["nord"], "sg_def": ["nordet"]}],
                    },
                }
                result = export_v2_translation.export(base, "deadbeef")
                bundle = json.loads(export_v2_translation.OUT.read_text("utf-8"))
            finally:
                export_v2_translation.ROOT = orig_root
                export_v2_translation.OUT = orig_out
                export_v2_translation.index_native_lexicons = orig_index

            self.assertEqual(result["stats"]["concepts"], 2)
            self.assertIn("første", bundle["maps"]["da"])
            self.assertIn("nordet", bundle["maps"]["da"])
            self.assertNotIn("förstare", bundle["maps"]["sv"])
            self.assertNotIn("norder", bundle["maps"]["sv"])

    def test_js_renders_morph_classes_cor_witness_and_round12_recheck_across_all_locales(self):
        self.assertIsNotNone(shutil.which("node"))
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const catalog = JSON.parse(fs.readFileSync('./learner-site/locales/catalog.json', 'utf8'));
const loc = require('./learner-site/localization.js');
const editionContract = require('./learner-site/edition-contract.js');

const payload = {
  schema: 'skandisk_v2_site_dictionary_v1',
  source_dictionary_sha256: 'deadbeef12345678',
  source_concept_ids: 3,
  aliases: { c_old_ng: 'c_ng_1' },
  audit_details: { recheck: true, borderline_count: 0, method: 'Hash draw' },
  summary: {
    concepts: 3220,
    accepted_forms: 3390,
    labels: { shared: 2900 },
    morphology: { cells: 24800, null_cells: 0 },
    ipa: { forms: 3390, null: 0 },
    coverage: { top_100: { concepts: { found: 98, of: 100, rate: 0.98 } } },
    conflicts: { entries_with_conflicts: 480 },
    audit: {
      auditor: 'GPT-6.2 Sol (independent blind recheck of Round 12)',
      round: 12,
      initial_review: { rows: 200, error_rows: 22, error_rate: 0.11, passed: false, same_sample: true },
      previous_rechecks: [{ rows: 200, error_rows: 13, error_rate: 0.065, passed: false }],
      rows: 200,
      error_rows: 6,
      error_rate: 0.03,
      limit: 0.05,
    },
  },
  entries: [
    {
      id: 'c_ng_1', r: 1, b: 1, p: 'A', m: 'first', f: 'første', l: 'shared',
      al: ['c_old_ng'],
      af: [{ f: 'første', ipa: 'ˈfœr.stə', cl: 'non_gradable', sl: { common: 'første', neuter: 'første', plural: 'første', definite: 'første' } }],
      ne: { sv: ['första'], da: ['første'], nb: ['første'] },
      se: {
        sv: ['första (första..1)'],
        da: [{ w: 'første', id: 'COR.31004', pt: true, ex: ['sense-21081997', 'sense-21027229'], cor: true }],
        nb: ['første (18890:1)'],
      },
    },
    {
      id: 'c_so_1', r: 2, b: 1, p: 'N', m: 'north', f: 'nord', l: 'shared',
      af: [{ f: 'nord', ipa: 'ˈnuːr', cl: 'singular_only', sl: { sg_ind: 'nord', sg_def: 'nordet', gen_sg_ind: 'nords', gen_sg_def: 'nordets' } }],
      ne: { sv: ['nord'], da: ['nord'], nb: ['nord'] },
      se: { sv: ['nord (nord..1)'], da: ['nord (sense-21000480-i1)'], nb: ['nord (40944:1)'] },
    },
  ],
};

function makeEl(id = '') {
  return {
    id, innerHTML: '', textContent: '', value: '', checked: false, open: false, hidden: false,
    dataset: {}, attrs: {}, classList: { add() {}, remove() {}, toggle() {} },
    listeners: {},
    addEventListener(k, fn) { (this.listeners[k] ??= []).push(fn); },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k] ?? null; },
    removeAttribute(k) { delete this.attrs[k]; },
    querySelectorAll() { return []; },
    querySelector() { return null; },
    replaceChildren() {},
    append() {},
    showModal() { this.open = true; },
    close() { this.open = false; },
    focus() {},
    getBoundingClientRect() { return { left: 0, right: 100, top: 0, bottom: 100 }; },
  };
}

const v2DictCode = fs.readFileSync('./learner-site/v2-dictionary.js', 'utf8');
const appCode = fs.readFileSync('./learner-site/app.js', 'utf8');

async function runLocaleChecks(locale) {
  const byElId = {
    'v2-main': makeEl('v2-main'),
    'v2-dialog': makeEl('v2-dialog'),
    'v2-dialog-content': makeEl('v2-dialog-content'),
    'v2-results': makeEl('v2-results'),
    'v2-close': makeEl('v2-close'),
    'v2-ortho-ae': makeEl('v2-ortho-ae'),
    'v2-ortho-ao': makeEl('v2-ortho-ao'),
    'v2-speaker': makeEl('v2-speaker'),
    'v2-conflicts-only': makeEl('v2-conflicts-only'),
    'v2-search': makeEl('v2-search'),
    'v2-pos': makeEl('v2-pos'),
    'v2-band': makeEl('v2-band'),
    'v2-label': makeEl('v2-label'),
  };
  const doc = {
    baseURI: `https://example.invalid/dictionary.html?lang=${locale}`,
    documentElement: { dataset: { assetVersion: 'v2-20261226' }, lang: locale },
    getElementById: id => byElId[id] || makeEl(id),
    querySelector: () => null,
    querySelectorAll: () => [],
    createElement: tag => makeEl(tag),
    addEventListener() {},
    dispatchEvent() {},
  };
  const env = {
    document: doc,
    location: { href: `https://example.invalid/dictionary.html?lang=${locale}`, search: `?lang=${locale}&id=c_old_ng`, hash: '' },
    history: { state: null, replaceState() {} },
    navigator: { languages: [locale] },
    CustomEvent: function(type, init) { this.type = type; this.detail = init?.detail; },
  };
  const ctrl = loc.createController(catalog, env);
  const ctx = {
    window: { UscanLocalization: { ...loc, ready: async () => ctrl }, addEventListener() {} },
    document: doc,
    location: env.location,
    fetch: async () => ({ ok: true, json: async () => payload }),
    Audio: function() { return { play: async () => {}, pause: () => {} }; },
    addEventListener() {},
    URLSearchParams, Promise, Map, Set, Number, String, Object, Array, Math, encodeURIComponent,
  };
  ctx.globalThis = ctx;
  vm.runInNewContext(v2DictCode, ctx);
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));

  const mainHtml = byElId['v2-main'].innerHTML;
  const expectedSeq = ['sv', 'da', 'nb'].includes(locale)
    ? '22/200 (11,0 %) → 13/200 (6,5 %) → 6/200 (3,0 %)'
    : '22/200 (11.0%) → 13/200 (6.5%) → 6/200 (3.0%)';
  assert.ok(mainHtml.includes(expectedSeq), `${locale} v2-main missing sequence ${expectedSeq}`);
  assert.ok(mainHtml.indexOf('22/200') < mainHtml.indexOf('13/200'), `${locale} v2-main order 22 < 13`);
  assert.ok(mainHtml.indexOf('13/200') < mainHtml.indexOf('6/200'), `${locale} v2-main order 13 < 6`);
  const sameSamplePhrase = {
    en: 'same-sample',
    sv: 'samma urval',
    da: 'samme stikprøve',
    nb: 'samme utvalg',
    project: 'samme utvalg',
  }[locale];
  assert.ok(mainHtml.includes(sameSamplePhrase), `${locale} v2-main missing same-sample wording`);
  assert.ok(!/independent blind review/i.test(mainHtml), `${locale} v2-main must not claim fresh blind review`);

  const ngModal = byElId['v2-dialog-content'].innerHTML;
  assert.ok(ngModal.includes(ctrl.message('v2dict.morph.nonGradable').text), `${locale} missing nonGradable`);
  assert.ok(ngModal.includes('COR.31004'), `${locale} missing COR.31004`);
  assert.ok(ngModal.includes(ctrl.message('v2dict.witnessCorRef').text), `${locale} missing COR ref label`);
  assert.ok(ngModal.includes(ctrl.message('v2dict.witnessPartial').text), `${locale} missing partial label`);
  assert.ok(ngModal.includes('sense-21081997'), `${locale} missing usage example 1`);
  assert.ok(ngModal.includes('sense-21027229'), `${locale} missing usage example 2`);
  assert.ok(!ngModal.includes(ctrl.message('v2dict.slot.comparative').text), `${locale} non_gradable should omit comparative`);

  const hashCtx = {
    ...ctx,
    location: { ...ctx.location, search: `?lang=${locale}`, hash: '#c_so_1' },
    window: { ...ctx.window, addEventListener() {} },
  };
  hashCtx.globalThis = hashCtx;
  vm.runInNewContext(v2DictCode, hashCtx);
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));
  const soModal = byElId['v2-dialog-content'].innerHTML;
  assert.ok(soModal.includes(ctrl.message('v2dict.morph.singularOnly').text), `${locale} missing singularOnly`);
  assert.ok(soModal.includes('sense-21000480-i1'), `${locale} missing hyphenated sense ID`);
  assert.ok(!soModal.includes(ctrl.message('v2dict.slot.pl_ind').text), `${locale} singular_only should omit pl_ind`);

  // Verify app.js Downloads and About pages present both initial and recheck results cleanly
  const appMain = makeEl('main');
  const appDialog = makeEl('word-dialog');
  const appDoc = {
    baseURI: `https://example.invalid/index.html?lang=${locale}#downloads`,
    documentElement: { dataset: { assetVersion: 'v2-20261226' }, lang: locale },
    querySelector: sel => sel === 'main' ? appMain : sel === '#word-dialog' ? appDialog : makeEl(sel),
    querySelectorAll: () => [],
    createElement: tag => makeEl(tag),
    addEventListener() {},
  };
  const appEnv = {
    document: appDoc,
    location: { href: `https://example.invalid/index.html?lang=${locale}#downloads`, hash: '#downloads', search: `?lang=${locale}` },
    history: { state: null, replaceState() {} },
    navigator: { languages: [locale] },
    CustomEvent: function(type, init) { this.type = type; this.detail = init?.detail; },
  };
  const appCtrl = loc.createController(catalog, appEnv);
  const successorCurr = { edition_binding: 'successor', edition_status: 'preview', edition_id: 'v2', entries: [], downloads: { fresh_apkg: './downloads/successor/successor-fresh.apkg', tsv: './downloads/successor/successor.tsv', readme: './downloads/successor/README.txt' } };
  const appCtx = {
    window: { UscanLocalization: { ...loc, ready: async () => appCtrl }, UscanEditionContract: editionContract, addEventListener() {}, scrollTo() {}, __appCtrl: appCtrl },
    document: appDoc,
    location: appEnv.location,
    fetch: async url => {
      if (url.includes('curriculum')) return { ok: true, json: async () => successorCurr };
      if (url.includes('v2-dictionary')) return { ok: true, json: async () => payload };
      return { ok: true, json: async () => ({ lessons: [], categories: [], rules: [] }) };
    },
    localStorage: { getItem: () => null, setItem() {} },
    Promise, Map, Set, Number, String, Object, Array, Math, encodeURIComponent,
  };
  appCtx.globalThis = appCtx;
  vm.createContext(appCtx);
  vm.runInContext(appCode, appCtx);
  vm.runInContext(`
    learnerLocale = window.__appCtrl;
    state.v2Dict = ${JSON.stringify(payload)};
    state.curriculum = ${JSON.stringify(successorCurr)};
    downloads();
  `, appCtx);
  const dlHtml = appMain.innerHTML;
  assert.ok(dlHtml.includes(expectedSeq), `${locale} downloads missing sequence ${expectedSeq}`);
  assert.ok(dlHtml.includes(sameSamplePhrase), `${locale} downloads missing same-sample wording`);
  assert.ok(dlHtml.indexOf('22/200') < dlHtml.indexOf('13/200'), `${locale} downloads order 22 < 13`);
  assert.ok(dlHtml.indexOf('13/200') < dlHtml.indexOf('6/200'), `${locale} downloads order 13 < 6`);
  const dlSummaryMatch = dlHtml.match(/skandisk-v2-summary\.json[^>]*>([\s\S]*?)<\/a>/);
  assert.ok(dlSummaryMatch && dlSummaryMatch[1].includes(expectedSeq), `${locale} v2LinkSummary missing sequence`);
  assert.ok(!/independent blind review/i.test(dlHtml), `${locale} downloads must not claim fresh blind review`);

  vm.runInContext(`about();`, appCtx);
  const aboutHtml = appMain.innerHTML;
  assert.ok(aboutHtml.includes(expectedSeq), `${locale} about missing sequence ${expectedSeq}`);
  assert.ok(aboutHtml.includes(sameSamplePhrase), `${locale} about missing same-sample wording`);
  assert.ok(aboutHtml.indexOf('22/200') < aboutHtml.indexOf('13/200'), `${locale} about order 22 < 13`);
  assert.ok(aboutHtml.indexOf('13/200') < aboutHtml.indexOf('6/200'), `${locale} about order 13 < 6`);
  const aboutSummaryMatch = aboutHtml.match(/skandisk-v2-summary\.json[^>]*>([\s\S]*?)<\/a>/);
  assert.ok(aboutSummaryMatch && aboutSummaryMatch[1].includes(expectedSeq), `${locale} v2SummaryLink missing sequence`);
  assert.ok(!/independent blind review/i.test(aboutHtml), `${locale} about must not claim fresh blind review`);
}

(async () => {
  for (const locale of ['en', 'sv', 'da', 'nb', 'project']) {
    await runLocaleChecks(locale);
  }
})();
"""
        result = subprocess.run(["node", "-e", script], cwd=ROOT, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_js_same_sample_sequence_variants(self):
        self.assertIsNotNone(shutil.which("node"))
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const catalog = JSON.parse(fs.readFileSync('./learner-site/locales/catalog.json', 'utf8'));
const loc = require('./learner-site/localization.js');
const editionContract = require('./learner-site/edition-contract.js');
const v2DictCode = fs.readFileSync('./learner-site/v2-dictionary.js', 'utf8');
const appCode = fs.readFileSync('./learner-site/app.js', 'utf8');

function makeEl(id = '') {
  return {
    id, innerHTML: '', textContent: '', value: '', checked: false, open: false, hidden: false,
    dataset: {}, attrs: {}, classList: { add() {}, remove() {}, toggle() {} },
    listeners: {},
    addEventListener(k, fn) { (this.listeners[k] ??= []).push(fn); },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k] ?? null; },
    removeAttribute(k) { delete this.attrs[k]; },
    querySelectorAll() { return []; },
    querySelector() { return null; },
    replaceChildren() {},
    append() {},
    showModal() { this.open = true; },
    close() { this.open = false; },
    focus() {},
    getBoundingClientRect() { return { left: 0, right: 100, top: 0, bottom: 100 }; },
  };
}

function makePayload(audit) {
  return {
    schema: 'skandisk_v2_site_dictionary_v1',
    source_dictionary_sha256: 'deadbeef12345678',
    audit_details: { recheck: true, borderline_count: 0, method: 'Hash draw' },
    summary: {
      concepts: 3220,
      accepted_forms: 3390,
      labels: { shared: 2900 },
      morphology: { cells: 24800, null_cells: 0 },
      ipa: { forms: 3390, null: 0 },
      coverage: { top_100: { concepts: { found: 98, of: 100, rate: 0.98 } } },
      conflicts: { entries_with_conflicts: 480 },
      audit,
    },
    entries: [{
      id: 'c_1', r: 1, b: 1, p: 'N', m: 'house', f: 'hus', l: 'shared',
      af: [{ f: 'hus', ipa: 'ˈhʉːs', cl: 'n', sl: { sg_ind: 'hus' } }],
      ne: { sv: ['hus'], da: ['hus'], nb: ['hus'] },
      se: { sv: ['hus'], da: ['hus'], nb: ['hus'] },
    }],
  };
}

async function checkVariant(audit, expectedSeq, forbidden) {
  const payload = makePayload(audit);
  const byElId = { 'v2-main': makeEl('v2-main'), 'v2-dialog': makeEl('v2-dialog'), 'v2-dialog-content': makeEl('v2-dialog-content'), 'v2-results': makeEl('v2-results'), 'v2-close': makeEl('v2-close'), 'v2-ortho-ae': makeEl('v2-ortho-ae'), 'v2-ortho-ao': makeEl('v2-ortho-ao'), 'v2-speaker': makeEl('v2-speaker'), 'v2-conflicts-only': makeEl('v2-conflicts-only'), 'v2-search': makeEl('v2-search'), 'v2-pos': makeEl('v2-pos'), 'v2-band': makeEl('v2-band'), 'v2-label': makeEl('v2-label') };
  const doc = { baseURI: 'https://example.invalid/dictionary.html?lang=en', documentElement: { dataset: { assetVersion: 'v2' }, lang: 'en' }, getElementById: id => byElId[id] || makeEl(id), querySelector: () => null, querySelectorAll: () => [], createElement: tag => makeEl(tag), addEventListener() {}, dispatchEvent() {} };
  const env = { document: doc, location: { href: doc.baseURI, search: '?lang=en', hash: '' }, history: { state: null, replaceState() {} }, navigator: { languages: ['en'] }, CustomEvent: function(t, i) { this.type = t; this.detail = i?.detail; } };
  const ctrl = loc.createController(catalog, env);
  const ctx = { window: { UscanLocalization: { ...loc, ready: async () => ctrl }, addEventListener() {} }, document: doc, location: env.location, fetch: async () => ({ ok: true, json: async () => payload }), Audio: function() { return { play: async () => {}, pause: () => {} }; }, addEventListener() {}, URLSearchParams, Promise, Map, Set, Number, String, Object, Array, Math, encodeURIComponent };
  ctx.globalThis = ctx;
  vm.runInNewContext(v2DictCode, ctx);
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));
  const v2Html = byElId['v2-main'].innerHTML;
  assert.ok(v2Html.includes(expectedSeq), `v2-dictionary.js missing ${expectedSeq}`);
  for (const bad of forbidden) assert.ok(!v2Html.includes(bad), `v2-dictionary.js unexpectedly had ${bad}`);

  const appMain = makeEl('main');
  const appDoc = { baseURI: 'https://example.invalid/index.html?lang=en#downloads', documentElement: { dataset: { assetVersion: 'v2' }, lang: 'en' }, querySelector: sel => sel === 'main' ? appMain : makeEl(sel), querySelectorAll: () => [], createElement: tag => makeEl(tag), addEventListener() {} };
  const appEnv = { document: appDoc, location: { href: appDoc.baseURI, hash: '#downloads', search: '?lang=en' }, history: { state: null, replaceState() {} }, navigator: { languages: ['en'] }, CustomEvent: function(t, i) { this.type = t; this.detail = i?.detail; } };
  const appCtrl = loc.createController(catalog, appEnv);
  const curr = { edition_binding: 'successor', edition_status: 'preview', edition_id: 'v2', entries: [], downloads: {} };
  const appCtx = { window: { UscanLocalization: { ...loc, ready: async () => appCtrl }, UscanEditionContract: editionContract, addEventListener() {}, scrollTo() {}, __appCtrl: appCtrl }, document: appDoc, location: appEnv.location, fetch: async () => ({ ok: true, json: async () => curr }), localStorage: { getItem: () => null, setItem() {} }, Promise, Map, Set, Number, String, Object, Array, Math, encodeURIComponent };
  appCtx.globalThis = appCtx;
  vm.createContext(appCtx);
  vm.runInNewContext(appCode, appCtx);
  vm.runInContext(`learnerLocale = window.__appCtrl; state.v2Dict = ${JSON.stringify(payload)}; state.curriculum = ${JSON.stringify(curr)}; downloads();`, appCtx);
  assert.ok(appMain.innerHTML.includes(expectedSeq), `downloads missing ${expectedSeq}`);
  for (const bad of forbidden) assert.ok(!appMain.innerHTML.includes(bad), `downloads unexpectedly had ${bad}`);
  vm.runInContext(`about();`, appCtx);
  assert.ok(appMain.innerHTML.includes(expectedSeq), `about missing ${expectedSeq}`);
  for (const bad of forbidden) assert.ok(!appMain.innerHTML.includes(bad), `about unexpectedly had ${bad}`);
}

(async () => {
  await checkVariant({
    auditor: 'GPT-6.2 Sol (independent blind recheck of Round 12)',
    round: 12,
    initial_review: { rows: 200, error_rows: 22, error_rate: 0.11, passed: false, same_sample: true },
    previous_rechecks: [
      { rows: 200, error_rows: 13, error_rate: 0.065, passed: false },
      { rows: 200, error_rows: 11, error_rate: 0.055, passed: false },
    ],
    rows: 200, error_rows: 4, error_rate: 0.02, limit: 0.05,
  }, '22/200 (11.0%) → 13/200 (6.5%) → 11/200 (5.5%) → 4/200 (2.0%)', []);

  await checkVariant({
    auditor: 'GPT-6.2 Sol (independent blind recheck of Round 12)',
    round: 12,
    initial_review: { rows: 200, error_rows: 22, error_rate: 0.11, passed: false, same_sample: true },
    previous_rechecks: [
      { rows: 200, error_rows: 13, error_rate: 0.065, passed: false },
      { rows: 200, error_rows: 4, error_rate: 0.02, passed: true },
    ],
    rows: 200, error_rows: 1, error_rate: 0.005, limit: 0.05,
  }, '22/200 (11.0%) → 13/200 (6.5%) → 4/200 (2.0%) → 1/200 (0.5%)', []);

  await checkVariant({
    auditor: 'GPT-6.2 Sol (independent blind recheck of Round 12)',
    round: 12,
    initial_review: { rows: 200, error_rows: 22, error_rate: 0.11, passed: false, same_sample: true, first_recheck_error_rows: 99 },
    previous_rechecks: [],
    rows: 200, error_rows: 5, error_rate: 0.025, limit: 0.05,
  }, '22/200 (11.0%) → 5/200 (2.5%)', ['99/200']);

  await checkVariant({
    auditor: 'Claude Opus 5.6 (independent blind recheck of Round 8)',
    round: 8,
    initial_review: { rows: 200, error_rows: 16, error_rate: 0.08, passed: false, same_sample: true, first_recheck_error_rows: 15 },
    rows: 200, error_rows: 5, error_rate: 0.025, limit: 0.05,
  }, '16/200 (8.0%) → 15/200 (7.5%) → 5/200 (2.5%)', []);
})();
"""
        result = subprocess.run(["node", "-e", script], cwd=ROOT, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_project_locale_modal_localizes_conflicts_status_labels_and_language_tags(self):
        self.assertIsNotNone(shutil.which("node"))
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const catalog = JSON.parse(fs.readFileSync('./learner-site/locales/catalog.json', 'utf8'));
const loc = require('./learner-site/localization.js');
const v2DictCode = fs.readFileSync('./learner-site/v2-dictionary.js', 'utf8');

const payload = {
  schema: 'skandisk_v2_site_dictionary_v1',
  source_dictionary_sha256: 'deadbeef12345678',
  audit_details: { recheck: false, borderline_count: 0, method: 'Hash draw' },
  summary: {
    concepts: 3,
    accepted_forms: 3,
    labels: { 'learn:sv': 1, 'learn:da': 1, 'learn:no': 1 },
    morphology: { cells: 3, null_cells: 0 },
    ipa: { forms: 3, null: 0 },
    coverage: { top_100: { concepts: { found: 3, of: 3, rate: 1.0 } } },
    conflicts: { entries_with_conflicts: 1 },
    audit: { auditor: 'Claude Opus 5.6 (independent blind review, Round 11)', round: 11, rows: 200, error_rows: 4, error_rate: 0.02, limit: 0.05 },
  },
  entries: [
    {
      id: 'c_cf_test', r: 1, b: 1, p: 'A', m: 'married', f: 'gift', l: 'learn:sv',
      af: [{ f: 'gift', ipa: 'ˈjɪft', cl: 'regular', sl: { common: 'gift' } }],
      ne: { sv: ['gift'], da: ['gift'], nb: ['gift'] },
      se: {
        sv: ['gift (gift..1)'],
        da: [{ w: 'gift', id: 'COR.12345', pt: true, ex: ['sense-99'], cor: true }],
        nb: ['gift (19587:2)'],
      },
      cf: [
        { k: 'false_friend', s: 'high', t: 'gift', a: { sv: 'False friend note in English.' } },
        { k: 'internal_homograph', s: 'medium', t: 'gift', a: { da: 'Internal homograph note in English.' } },
        { k: 'english_false_friend', s: 'low', t: 'gift', a: { en: 'English false friend note in English.' } },
        { k: 'register', s: 'high', t: 'tøs', a: { no: 'Register note in English.' } },
      ],
    },
    {
      id: 'c_da_test', r: 2, b: 1, p: 'ADV', m: 'maybe', f: 'kanske', l: 'learn:da',
      af: [{ f: 'kanske', ipa: 'ˈkɑn.skə', cl: 'invariable', sl: { base: 'kanske' } }],
      ne: { sv: ['kanske'], da: ['måske'], nb: ['kanskje'] },
      se: { sv: ['kanske (kanske..1)'], da: ['måske (sense-1)'], nb: ['kanskje (1:1)'] },
    },
    {
      id: 'c_no_test', r: 3, b: 1, p: 'ADV', m: 'now', f: 'nu', l: 'learn:no',
      af: [{ f: 'nu', ipa: 'ˈnʉː', cl: 'invariable', sl: { base: 'nu' } }],
      ne: { sv: ['nu'], da: ['nu'], nb: ['nå'] },
      se: { sv: ['nu (nu..1)'], da: ['nu (sense-2)'], nb: ['nå (2:1)'] },
    },
  ],
};

function makeEl(id = '') {
  return {
    id, innerHTML: '', textContent: '', value: '', checked: false, open: false, hidden: false,
    dataset: {}, attrs: {}, classList: { add() {}, remove() {}, toggle() {} },
    listeners: {},
    addEventListener(k, fn) { (this.listeners[k] ??= []).push(fn); },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k] ?? null; },
    removeAttribute(k) { delete this.attrs[k]; },
    querySelectorAll() { return []; },
    querySelector() { return null; },
    replaceChildren() {},
    append() {},
    showModal() { this.open = true; },
    close() { this.open = false; },
    focus() {},
    getBoundingClientRect() { return { left: 0, right: 100, top: 0, bottom: 100 }; },
  };
}

(async () => {
  const byElId = {
    'v2-main': makeEl('v2-main'), 'v2-dialog': makeEl('v2-dialog'), 'v2-dialog-content': makeEl('v2-dialog-content'),
    'v2-results': makeEl('v2-results'), 'v2-close': makeEl('v2-close'), 'v2-ortho-ae': makeEl('v2-ortho-ae'),
    'v2-ortho-ao': makeEl('v2-ortho-ao'), 'v2-speaker': makeEl('v2-speaker'), 'v2-conflicts-only': makeEl('v2-conflicts-only'),
    'v2-search': makeEl('v2-search'), 'v2-pos': makeEl('v2-pos'), 'v2-band': makeEl('v2-band'), 'v2-label': makeEl('v2-label'),
  };
  const doc = {
    baseURI: 'https://example.invalid/dictionary.html?lang=project',
    documentElement: { dataset: { assetVersion: 'v2' }, lang: 'x-skandisk' },
    getElementById: id => byElId[id] || makeEl(id),
    querySelector: () => null, querySelectorAll: () => [], createElement: tag => makeEl(tag),
    addEventListener() {}, dispatchEvent() {},
  };
  const env = {
    document: doc,
    location: { href: 'https://example.invalid/dictionary.html?lang=project&id=c_cf_test', search: '?lang=project&id=c_cf_test', hash: '' },
    history: { state: null, replaceState() {} }, navigator: { languages: ['en'] },
    CustomEvent: function(t, i) { this.type = t; this.detail = i?.detail; },
  };
  const ctrl = loc.createController(catalog, env);
  const ctx = {
    window: { UscanLocalization: { ...loc, ready: async () => ctrl }, addEventListener() {} },
    document: doc, location: env.location,
    fetch: async () => ({ ok: true, json: async () => payload }),
    Audio: function() { return { play: async () => {}, pause: () => {} }; },
    addEventListener() {}, URLSearchParams, Promise, Map, Set, Number, String, Object, Array, Math, encodeURIComponent,
  };
  ctx.globalThis = ctx;
  vm.runInNewContext(v2DictCode, ctx);
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));

  const mainHtml = byElId['v2-main'].innerHTML;
  const resultsHtml = byElId['v2-results'].innerHTML;
  const modalHtml = byElId['v2-dialog-content'].innerHTML;

  // Verify learn:sv, learn:da, learn:no are localized in project locale (both filter dropdown and table/modal tags)
  const prMsgs = catalog.locales.project.messages;
  for (const labelKey of ['v2dict.label.learn_sv', 'v2dict.label.learn_da', 'v2dict.label.learn_no']) {
    const expected = prMsgs[labelKey].text;
    assert.ok(mainHtml.includes(`>${expected}</option>`), `v2-label filter missing localized ${labelKey}: ${expected}`);
    assert.ok(resultsHtml.includes(`>${expected}</span>`), `table missing localized ${labelKey}: ${expected}`);
  }
  assert.ok(!resultsHtml.includes('>learn:sv<'), 'raw learn:sv leaked in table');
  assert.ok(!resultsHtml.includes('>learn:da<'), 'raw learn:da leaked in table');
  assert.ok(!resultsHtml.includes('>learn:no<'), 'raw learn:no leaked in table');

  // Verify table SV/DA/NO spans carry explicit source lang tags
  assert.ok(resultsHtml.includes('<span lang="sv"><b>SV</b> gift</span>'), 'table missing lang="sv"');
  assert.ok(resultsHtml.includes('<span lang="da"><b>DA</b> gift</span>'), 'table missing lang="da"');
  assert.ok(resultsHtml.includes('<span lang="nb"><b>NO</b> gift</span>'), 'table missing lang="nb"');

  // Verify .v2-conflict-meta uses localized Skandisk labels, does NOT carry lang="en", and wraps c.t in lang="x-skandisk"
  const metaMatches = [...modalHtml.matchAll(/<div class="v2-conflict-meta"([^>]*)>([\s\S]*?)<\/div>/g)];
  assert.equal(metaMatches.length, 4, 'expected 4 conflict cards');
  for (const [full, attrs, inner] of metaMatches) {
    assert.ok(!attrs.includes('lang="en"'), `conflict meta must not carry lang="en": ${full}`);
    assert.ok(inner.includes('<span lang="x-skandisk">'), `conflict meta must wrap trigger form in lang="x-skandisk": ${full}`);
    for (const rawEn of ['false friend', 'internal homograph', 'english false friend', '· high', '· medium', '· low', '· note']) {
      assert.ok(!inner.toLowerCase().includes(rawEn), `raw English "${rawEn}" leaked into conflict meta: ${full}`);
    }
  }
  assert.ok(metaMatches[0][2].includes(`${prMsgs['v2dict.conflictKind.false_friend'].text} · ${prMsgs['v2dict.conflictSeverity.high'].text}`));
  assert.ok(metaMatches[1][2].includes(`${prMsgs['v2dict.conflictKind.internal_homograph'].text} · ${prMsgs['v2dict.conflictSeverity.medium'].text}`));
  assert.ok(metaMatches[2][2].includes(`${prMsgs['v2dict.conflictKind.english_false_friend'].text} · ${prMsgs['v2dict.conflictSeverity.low'].text}`));
  assert.ok(metaMatches[3][2].includes(`${prMsgs['v2dict.conflictKind.register'].text} · ${prMsgs['v2dict.conflictSeverity.high'].text}`));
  assert.ok(metaMatches[3][2].includes('<span lang="x-skandisk">tøs</span>'));

  // Verify English meaning & notes keep lang="en" and localized English-reference badge/hint are present
  assert.ok(modalHtml.includes('<p class="definition" lang="en">married</p>'), 'meaning must carry lang="en"');
  assert.ok(modalHtml.includes('<span lang="en">False friend note in English.</span>'), 'speaker note must carry lang="en"');
  assert.ok(modalHtml.includes(prMsgs['v2dict.englishReferenceBadge'].text), 'missing localized English reference badge');
  assert.ok(modalHtml.includes(prMsgs['v2dict.englishReferenceNotesHint'].text), 'missing localized English reference notes hint');

  // Verify source dictionary witness <dd> carry explicit source langs while provenance tags keep x-skandisk
  assert.ok(modalHtml.includes('<dd lang="sv">gift (gift..1)</dd>'), 'sourcesHtml missing lang="sv"');
  assert.ok(modalHtml.includes('<dd lang="da">gift (<code>COR.12345</code> · <span lang="x-skandisk">COR-lemmahenvisning</span> · <span lang="x-skandisk">delvis</span> · <span lang="x-skandisk">brukseksempler: <code>sense-99</code></span>)</dd>'), 'sourcesHtml missing lang="da" with x-skandisk provenance tags');
  assert.ok(modalHtml.includes('<dd lang="nb">gift (19587:2)</dd>'), 'sourcesHtml missing lang="nb"');
})();
"""
        result = subprocess.run(["node", "-e", script], cwd=ROOT, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_anki_upgrade_constants_and_readme_alias_suspension_and_passing_prior_recheck(self):
        self.assertGreater(build_v2_anki_and_audio.NOTE_UPDATED, 1798308000)
        self.assertEqual(build_v2_anki_and_audio.MODEL_ID, 1798243201)
        self.assertEqual(build_v2_anki_and_audio.DECK_ID, 1798243202)

        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            aliases = {f"c_old_{24 - i:02d}": f"c_canon_{24 - i:02d}" for i in range(25)}
            canonical_forms = {f"c_canon_{i:02d}": f"ord{i:02d}" for i in range(24)}
            readme_path = tmp / "README-aliases.txt"
            summary = {
                "concepts": 3225,
                "audit": {
                    "auditor": "GPT-6.2 Sol (independent blind recheck of Round 12)",
                    "round": 12,
                    "initial_review": {
                        "rows": 200,
                        "error_rows": 22,
                        "error_rate": 0.11,
                        "passed": False,
                        "same_sample": True,
                    },
                    "previous_rechecks": [
                        {"rows": 200, "error_rows": 13, "error_rate": 0.065, "passed": False},
                        {"rows": 200, "error_rows": 4, "error_rate": 0.02, "passed": True},
                    ],
                    "rows": 200,
                    "error_rows": 1,
                    "error_rate": 0.005,
                    "limit": 0.05,
                    "errors_by_criterion": {"sense": 1},
                },
            }
            build_v2_anki_and_audio.write_readme(
                readme_path,
                summary,
                {"notes": 3225, "media_files": 3225},
                123456,
                aliases=aliases,
                canonical_forms=canonical_forms,
                audit_details={"recheck": True, "borderline_count": 0},
            )
            text = readme_path.read_text("utf-8")
            self.assertIn("Upgrading from an earlier v2 deck (optional alias note suspension):", text)
            self.assertIn('"Update notes: if newer"', text)
            self.assertIn("preserving\n  any private edits you made more recently", text)
            self.assertIn("25 retired duplicate alias notes", text)
            self.assertIn("suspend (rather than delete)", text)
            self.assertIn("Ctrl+J (Toggle Suspend)", text)
            expected_query = f"-is:suspended ({' OR '.join(f'ConceptId:c_old_{i:02d}' for i in range(25))})"
            self.assertIn(expected_query, text)
            self.assertIn("c_old_00 -> c_canon_00 (ord00)", text)
            self.assertIn("c_old_24 -> c_canon_24\n", text)
            self.assertLess(text.index("c_old_00 -> c_canon_00"), text.index("c_old_23 -> c_canon_23"))
            self.assertIn("1st recheck found 13 of 200 rows (6.5%)", text)
            self.assertIn("2nd recheck found 4 of 200 rows (2.0%)", text)
            self.assertIn("1 of 200 rows (0.5%)", text)
            self.assertIn("22/200 = 11.0% -> 13/200 = 6.5% -> 4/200 = 2.0% -> 1/200 = 0.5%", text)

    def test_downloads_alias_upgrade_guide_across_all_locales(self):
        self.assertIsNotNone(shutil.which("node"))
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const catalog = JSON.parse(fs.readFileSync('./learner-site/locales/catalog.json', 'utf8'));
const loc = require('./learner-site/localization.js');
const editionContract = require('./learner-site/edition-contract.js');
const appCode = fs.readFileSync('./learner-site/app.js', 'utf8');

function makeEl(id = '') {
  return {
    id, innerHTML: '', textContent: '', value: '', checked: false, open: false, hidden: false,
    lang: '', dataset: {}, attrs: {}, classList: { add() {}, remove() {}, toggle() {} },
    listeners: {},
    addEventListener(k, fn) { (this.listeners[k] ??= []).push(fn); },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k] ?? null; },
    removeAttribute(k) { delete this.attrs[k]; },
    querySelectorAll() { return []; },
    querySelector() { return null; },
    replaceChildren() {},
    append() {},
    focus() {},
  };
}

function makePayload(aliases) {
  return {
    schema: 'skandisk_v2_site_dictionary_v1',
    source_dictionary_sha256: 'deadbeef12345678',
    aliases,
    audit_details: { recheck: true, borderline_count: 0, method: 'Hash draw' },
    summary: {
      concepts: 3225,
      accepted_forms: 3390,
      labels: { shared: 2900 },
      morphology: { cells: 24800, null_cells: 0 },
      ipa: { forms: 3390, null: 0 },
      coverage: { top_100: { concepts: { found: 98, of: 100, rate: 0.98 } } },
      conflicts: { entries_with_conflicts: 480 },
      audit: {
        auditor: 'GPT-6.2 Sol (independent blind recheck of Round 12)',
        round: 12,
        initial_review: { rows: 200, error_rows: 22, error_rate: 0.11, passed: false, same_sample: true },
        previous_rechecks: [
          { rows: 200, error_rows: 13, error_rate: 0.065, passed: false },
          { rows: 200, error_rows: 4, error_rate: 0.02, passed: true },
        ],
        rows: 200,
        error_rows: 1,
        error_rate: 0.005,
        limit: 0.05,
      },
    },
    entries: [
      { id: 'c_canon_1', r: 1, b: 1, p: 'N', m: 'house', f: 'hus', l: 'shared', af: [{ f: 'hus', ipa: 'ˈhʉːs', cl: 'n', sl: { sg_ind: 'hus' } }], ne: { sv: ['hus'], da: ['hus'], nb: ['hus'] }, se: { sv: [], da: [], nb: [] } },
      { id: 'c_canon_2', r: 2, b: 1, p: 'N', m: 'car', f: 'bil', l: 'shared', af: [{ f: 'bil', ipa: 'ˈbiːl', cl: 'n', sl: { sg_ind: 'bil' } }], ne: { sv: ['bil'], da: ['bil'], nb: ['bil'] }, se: { sv: [], da: [], nb: [] } },
    ],
  };
}

async function runLocale(locale, aliases) {
  const copyBtn = makeEl('copy-btn');
  const statusEl = makeEl('copy-status');
  const appMain = makeEl('main');
  appMain.querySelector = sel => sel === '.v2-alias-copy' ? copyBtn : sel === '.v2-alias-copy-status' ? statusEl : null;
  const appDoc = {
    baseURI: `https://example.invalid/index.html?lang=${locale}#downloads`,
    documentElement: { dataset: { assetVersion: 'v2-20261227' }, lang: locale },
    querySelector: sel => sel === 'main' ? appMain : makeEl(sel),
    querySelectorAll: () => [],
    createElement: tag => makeEl(tag),
    addEventListener() {},
  };
  const appEnv = {
    document: appDoc,
    location: { href: appDoc.baseURI, hash: '#downloads', search: `?lang=${locale}` },
    history: { state: null, replaceState() {} },
    navigator: { languages: [locale] },
    CustomEvent: function(t, i) { this.type = t; this.detail = i?.detail; },
  };
  const appCtrl = loc.createController(catalog, appEnv);
  const copied = [];
  const curr = { edition_binding: 'successor', edition_status: 'preview', edition_id: 'v2', entries: [], downloads: {} };
  const payload = makePayload(aliases);
  const appCtx = {
    window: { UscanLocalization: { ...loc, ready: async () => appCtrl }, UscanEditionContract: editionContract, addEventListener() {}, scrollTo() {}, __appCtrl: appCtrl },
    document: appDoc,
    location: appEnv.location,
    navigator: { clipboard: { writeText: async text => { copied.push(text); } } },
    fetch: async () => ({ ok: true, json: async () => curr }),
    localStorage: { getItem: () => null, setItem() {} },
    Promise, Map, Set, Number, String, Object, Array, Math, encodeURIComponent,
  };
  appCtx.globalThis = appCtx;
  vm.createContext(appCtx);
  vm.runInNewContext(appCode, appCtx);
  vm.runInNewContext(`learnerLocale = window.__appCtrl; state.v2Dict = ${JSON.stringify(payload)}; state.curriculum = ${JSON.stringify(curr)}; downloads();`, appCtx);
  return { html: appMain.innerHTML, copyBtn, statusEl, copied, msgs: catalog.locales[locale].messages };
}

(async () => {
  const aliases = { c_old_z: 'c_canon_2', c_old_a: 'c_canon_1' };
  const expectedQuery = '-is:suspended (ConceptId:c_old_a OR ConceptId:c_old_z)';
  for (const locale of ['en', 'sv', 'da', 'nb', 'project']) {
    const res = await runLocale(locale, aliases);
    const v2SectionMatch = res.html.match(/<section id="v2-downloads"[^>]*>([\s\S]*?)<\/section>/);
    assert.ok(v2SectionMatch, `${locale} missing #v2-downloads section`);
    const v2Section = v2SectionMatch[1];
    assert.ok(v2Section.includes('<details class="v2-alias-upgrade">'), `${locale} missing .v2-alias-upgrade inside #v2-downloads`);
    assert.ok(v2Section.includes(expectedQuery), `${locale} missing sorted ConceptId OR query`);
    assert.ok(v2Section.includes('<a href="./dictionary.html?id=c_canon_1"'), `${locale} missing c_canon_1 link`);
    assert.ok(v2Section.includes('<a href="./dictionary.html?id=c_canon_2"'), `${locale} missing c_canon_2 link`);
    assert.ok(v2Section.indexOf('c_old_a') < v2Section.indexOf('c_old_z'), `${locale} alias list not sorted`);
    const esc = v => String(v).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const expectedSummary = res.msgs['learner.downloads.v2AliasUpgradeSummary'].text.replace('{count}', '2');
    assert.ok(v2Section.includes(esc(expectedSummary)), `${locale} missing localized summary`);
    assert.ok(v2Section.includes(esc(res.msgs['learner.downloads.v2AliasCopyBtn'].text)), `${locale} missing localized copy button`);
    assert.ok(v2Section.includes(esc(res.msgs['learner.downloads.v2AliasMapLabel'].text)), `${locale} missing localized map label`);
    if (locale === 'project') {
      assert.ok(!v2Section.includes('Upgrading from an earlier v2 deck'), 'project leaked English summary');
      assert.ok(!v2Section.includes('Copy Anki Browse query'), 'project leaked English copy button');
    }
    assert.equal(res.copyBtn.listeners.click?.length, 1, `${locale} copy button listener missing`);
    res.copyBtn.listeners.click[0]();
    await new Promise(r => setImmediate(r));
    assert.deepEqual(res.copied, [expectedQuery], `${locale} clipboard copy mismatch`);
    assert.equal(res.statusEl.textContent, res.msgs['learner.downloads.v2AliasCopied'].text, `${locale} copied status mismatch`);

    const emptyRes = await runLocale(locale, {});
    assert.ok(!emptyRes.html.includes('v2-alias-upgrade'), `${locale} should hide alias upgrade when aliases empty`);
  }
})();
"""
        result = subprocess.run(["node", "-e", script], cwd=ROOT, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_export_v2_translation_when_concept_and_derived_time_phrases(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import export_v2_translation

        by_src = {(lang, src, slot): (target, cid) for lang, src, target, _pos, slot, cid, _m in export_v2_translation.CLOSED_MAPPINGS}
        for lang, src in (("sv", "när"), ("da", "hvornår"), ("nb", "når")):
            self.assertEqual(by_src[(lang, src, "wh_adverb")], ("når", "c_02e66faa31"), (lang, src))
        for lang, src in (("sv", "var"), ("da", "hvor"), ("nb", "hvor")):
            self.assertEqual(by_src[(lang, src, "wh_adverb")], ("hvor", "c_0048fe22ab"), (lang, src))
        for lang, src in (("sv", "ett"), ("da", "et"), ("nb", "et")):
            self.assertEqual(by_src[(lang, src, "article_n")][0], "et", (lang, src))

        entries = [{"id": "c_f7bcd6dce3", "primary_form": "af og til"}]
        cid_to_idx = {"c_f7bcd6dce3": 0}
        phrases = export_v2_translation.build_time_phrases(entries, cid_to_idx)
        self.assertEqual(phrases["sv"]["ibland"], "af og til")
        self.assertEqual(phrases["sv"]["då och då"], "af og til")
        self.assertEqual(phrases["da"]["nogle gange"], "af og til")
        self.assertEqual(phrases["da"]["af og til"], "af og til")
        self.assertEqual(phrases["nb"]["av og til"], "af og til")
        self.assertEqual(phrases["nb"]["noen ganger"], "af og til")

        # Also verify derivation works if c_f7bcd6dce3 resolves through an alias mapping.
        aliased_entries = [{"id": "c_canon_sometimes", "primary_form": "af og til", "aliases": ["c_f7bcd6dce3"]}]
        aliased_idx = {"c_canon_sometimes": 0, "c_f7bcd6dce3": 0}
        aliased_phrases = export_v2_translation.build_time_phrases(aliased_entries, aliased_idx)
        self.assertEqual(aliased_phrases["sv"]["ibland"], "af og til")
        self.assertEqual(aliased_phrases["nb"]["noen ganger"], "af og til")

    def test_v2_dictionary_js_inflection_search_and_nfc_normalization(self):
        self.assertIsNotNone(shutil.which("node"))
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const catalog = JSON.parse(fs.readFileSync('./learner-site/locales/catalog.json', 'utf8'));
const payload = JSON.parse(fs.readFileSync('./learner-site/data/v2-dictionary.json', 'utf8'));
const loc = require('./learner-site/localization.js');
const v2DictCode = fs.readFileSync('./learner-site/v2-dictionary.js', 'utf8').replace(
  '  function filteredEntries()',
  '  globalThis.__search = (q, opts = {}) => { state.query = q; state.speaker = opts.speaker || ""; state.conflictsOnly = Boolean(opts.conflictsOnly); return filteredEntries(); }; globalThis.__rank = (id, q) => rankEntry(resolveEntry(id), norm(q)); function filteredEntries()'
);

function makeEl(id = '') {
  return {
    id, innerHTML: '', textContent: '', value: '', checked: false, open: false, hidden: false,
    dataset: {}, attrs: {}, classList: { add() {}, remove() {}, toggle() {} },
    listeners: {},
    addEventListener(k, fn) { (this.listeners[k] ??= []).push(fn); },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k] ?? null; },
    removeAttribute(k) { delete this.attrs[k]; },
    querySelectorAll() { return []; },
    querySelector() { return null; },
    replaceChildren() {},
    append() {},
    showModal() { this.open = true; },
    close() { this.open = false; },
    focus() {},
    getBoundingClientRect() { return { left: 0, right: 100, top: 0, bottom: 100 }; },
  };
}

(async () => {
  const byElId = {
    'v2-main': makeEl('v2-main'), 'v2-dialog': makeEl('v2-dialog'), 'v2-dialog-content': makeEl('v2-dialog-content'),
    'v2-results': makeEl('v2-results'), 'v2-close': makeEl('v2-close'), 'v2-ortho-ae': makeEl('v2-ortho-ae'),
    'v2-ortho-ao': makeEl('v2-ortho-ao'), 'v2-speaker': makeEl('v2-speaker'), 'v2-conflicts-only': makeEl('v2-conflicts-only'),
    'v2-search': makeEl('v2-search'), 'v2-pos': makeEl('v2-pos'), 'v2-band': makeEl('v2-band'), 'v2-label': makeEl('v2-label'),
  };
  const doc = {
    baseURI: 'https://example.invalid/dictionary.html',
    documentElement: { dataset: { assetVersion: 'v2' }, lang: 'en' },
    getElementById: id => byElId[id] || makeEl(id),
    querySelector: () => null, querySelectorAll: () => [], createElement: tag => makeEl(tag),
    addEventListener() {}, dispatchEvent() {},
  };
  const env = {
    document: doc,
    location: { href: 'https://example.invalid/dictionary.html', search: '', hash: '' },
    history: { state: null, replaceState() {} }, navigator: { languages: ['en'] },
    CustomEvent: function(t, i) { this.type = t; this.detail = i?.detail; },
  };
  const ctrl = loc.createController(catalog, env);
  const ctx = {
    window: { UscanLocalization: { ...loc, ready: async () => ctrl }, addEventListener() {} },
    document: doc, location: env.location,
    fetch: async () => ({ ok: true, json: async () => payload }),
    Audio: function() { return { play: async () => {}, pause: () => {} }; },
    addEventListener() {}, URLSearchParams, Promise, Map, Set, WeakMap, Number, String, Object, Array, Math, encodeURIComponent,
  };
  ctx.globalThis = ctx;
  vm.runInNewContext(v2DictCode, ctx);
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));

  // Every inflection cell (and its ä/ö NFD form) must reach its containing entry.
  let checked = 0;
  for (const e of payload.entries) {
    for (const af of e.af) {
      for (const form of Object.values(af.sl || {})) {
        checked++;
        assert.ok(Number.isFinite(ctx.__rank(e.id, form)), `missed inflection ${form} on ${e.id}`);
        const nfd = form.replace(/æ/g, 'ä').replace(/ø/g, 'ö').normalize('NFD');
        assert.ok(Number.isFinite(ctx.__rank(e.id, nfd)), `missed NFD inflection ${nfd} on ${e.id}`);
      }
    }
  }
  assert.ok(checked >= 27000, `expected >= 27000 inflection cells, got ${checked}`);

  // Specific regression queries (exact inflections, alternatives, NFD, article, exact headword ranking).
  const expectedTop = [
    ['torde', 'c_50bd3f54b2'],
    ['tort', 'c_50bd3f54b2'],
    ['tør', 'c_50bd3f54b2'],
    ['tør'.replace('ø', 'ö').normalize('NFD'), 'c_50bd3f54b2'],
    ['kostbar', 'c_b7126f2256'],
    ['kostbart', 'c_b7126f2256'],
    ['ydre', 'c_2c42911fbd'],
    ['bøkerne', 'c_c0d386cfa2'],
    ['bökerne', 'c_c0d386cfa2'],
    ['bökerne'.normalize('NFD'), 'c_c0d386cfa2'],
    ['husene', 'c_40fd751a2c'],
    ['sovet', 'c_a0884800f9'],
    ['et', 'c_03968a1de5'],
    ['gør', 'c_8066de0a9a'],
  ];
  for (const [q, cid] of expectedTop) {
    const hits = ctx.__search(q);
    assert.ok(hits.length > 0, `no hits for ${q}`);
    assert.equal(hits[0].id, cid, `expected ${cid} first for ${q}, got ${hits[0].id} (${hits[0].f})`);
  }

  // Exact headword ranks ahead of inflected form (rank 1 vs rank 2).
  assert.equal(ctx.__rank('c_40fd751a2c', 'hus'), 1);
  assert.equal(ctx.__rank('c_40fd751a2c', 'husene'), 2);

  // Alias ID lookup still returns rank 0 and resolves the canonical entry.
  const firstAlias = Object.entries(payload.aliases || {})[0];
  assert.ok(firstAlias, 'expected aliases in v2-dictionary.json');
  const [aliasId, canonId] = firstAlias;
  assert.equal(ctx.__rank(aliasId, aliasId), 0);
  const aliasHits = ctx.__search(aliasId);
  assert.equal(aliasHits[0].id, canonId);

  // Speaker filter still restricts conflictsOnly results.
  const enConflicts = ctx.__search('gift', { speaker: 'en', conflictsOnly: true });
  assert.ok(enConflicts.length > 0 && enConflicts.every(e => (e.cf || []).some(c => c.a && Object.hasOwn(c.a, 'en'))));
})();
"""
        result = subprocess.run(["node", "-e", script], cwd=ROOT, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_anki_alternative_ipa_and_backup_reminder_and_borderline(self):
        import sqlite3
        import zipfile

        # Verify format_inflections includes IPA for every alternative form.
        sample = {
            "af": [
                {"f": "dyr", "ipa": "ˈdyːr", "sl": {"common": "dyr", "neuter": "dyrt"}},
                {"f": "kostbar", "ipa": "ˈkɔstˌbɑːr", "sl": {"common": "kostbar", "neuter": "kostbart"}},
            ]
        }
        rendered = build_v2_anki_and_audio.format_inflections(sample)
        self.assertIn('<strong>dyr</strong> <span class="ipa">/ˈdyːr/</span>', rendered)
        self.assertIn('<strong>kostbar</strong> <span class="ipa">/ˈkɔstˌbɑːr/</span>', rendered)

        # Verify the built .apkg displays kostbar /ˈkɔstˌbɑːr/ and ydre /ˈʏd.rə/ in Inflections.
        apkg = ROOT / "learner-site" / "downloads" / "v2" / "skandisk-v2.apkg"
        with zipfile.ZipFile(apkg, "r") as zf, tempfile.NamedTemporaryFile(suffix=".anki2") as tf:
            tf.write(zf.read("collection.anki2"))
            tf.flush()
            con = sqlite3.connect(tf.name)
            dyr_flds = con.execute("SELECT flds FROM notes WHERE guid = 'skandisk-v2-c_b7126f2256'").fetchone()[0].split("\x1f")
            uts_flds = con.execute("SELECT flds FROM notes WHERE guid = 'skandisk-v2-c_2c42911fbd'").fetchone()[0].split("\x1f")
            con.close()
        self.assertIn('<strong>kostbar</strong> <span class="ipa">/ˈkɔstˌbɑːr/</span>', dyr_flds[12])
        self.assertIn('<strong>ydre</strong> <span class="ipa">/ˈʏd.rə/</span>', uts_flds[12])

        # Verify backup reminder and 12 borderline observations in built README.txt and backup reminder across 5 locales.
        readme = (ROOT / "learner-site" / "downloads" / "v2" / "README.txt").read_text("utf-8")
        self.assertIn("Before upgrading, back up your Anki collection", readme)
        self.assertIn("12 borderline observations", readme)
        catalog = json.loads((ROOT / "learner-site" / "locales" / "catalog.json").read_text("utf-8"))
        for loc, token in (("en", "back up"), ("sv", "Säkerhetskopiera"), ("da", "sikkerhedskopi"), ("nb", "sikkerhetskopi"), ("project", "sikkerhetskopi")):
            body = catalog["locales"][loc]["messages"]["learner.downloads.v2AliasUpgradeBody"]["text"]
            self.assertIn(token, body, loc)

    def test_v2_lessons_and_locales_aligned_with_dictionary(self):
        lessons_en = json.loads((ROOT / "learner-site" / "lessons-v2.json").read_text("utf-8"))
        by_id = {lesson["id"]: lesson for lesson in lessons_en["lessons"]}

        # Numbers: nul (not null), tjugo to (not tjue to), numeral ett vs article et.
        nums = by_id["numbers"]
        nums_blob = json.dumps(nums, ensure_ascii=False)
        self.assertIn("nul, en/ett", nums_blob)
        self.assertNotIn("null,", nums_blob)
        self.assertIn("tjugo to", nums_blob)
        self.assertNotIn("tjue", nums_blob)
        self.assertEqual(nums["quiz"]["options"][nums["quiz"]["answer"]], "tjugo to")
        self.assertIn("indefinite article et", nums["rules"][0])

        # Questions-negation IPA for når matches dictionary /ˈnɔr/.
        self.assertIn("når /ˈnɔr/", by_id["questions-negation"]["rules"][3])
        self.assertNotIn("ˈnoːr", by_id["questions-negation"]["rules"][3])

        # Nouns: 3 singular-only direction nouns (4 slots) and ett vs article et.
        nouns_blob = json.dumps(by_id["nouns"], ensure_ascii=False)
        self.assertNotIn("Every Skandisk v2 noun has a complete 8-slot", nouns_blob)
        self.assertNotIn("Every noun in the v2 dictionary lists all 8", nouns_blob)
        self.assertIn("nord, syd, øst", nouns_blob)
        self.assertIn("4 singular slots", nouns_blob)

        # Comparison: 14 non-gradable adjectives, -st on -ig/-som, definite superlative -e qualification.
        comp_blob = json.dumps(by_id["comparison"], ensure_ascii=False)
        self.assertNotIn("listed directly in every v2 adjective", comp_blob)
        self.assertIn("Fourteen non-gradable", comp_blob)
        self.assertIn("den kunstigste", comp_blob)

        # Verify all 4 localized lesson bundles stay synchronized and free of stale contradictions.
        for loc in ("project", "sv", "da", "nb"):
            loc_data = json.loads((ROOT / "learner-site" / "locales" / "lessons" / "skandisk-v2" / f"{loc}.json").read_text("utf-8"))
            l_nums = json.dumps(loc_data["lessons"]["numbers"], ensure_ascii=False)
            self.assertIn("nul, en/ett", l_nums, loc)
            self.assertIn("tjugo to", l_nums, loc)
            self.assertNotIn("tjue to", l_nums, loc)
            self.assertNotIn("tjueførste", l_nums, loc)
            self.assertEqual(loc_data["lessons"]["numbers"]["quiz"]["options"][1], "tjugo to", loc)
            self.assertIn("når /ˈnɔr/", loc_data["lessons"]["questions-negation"]["rules"][3], loc)
            l_nouns = json.dumps(loc_data["lessons"]["nouns"], ensure_ascii=False)
            self.assertIn("nord, syd, øst", l_nouns, loc)
            l_comp = json.dumps(loc_data["lessons"]["comparison"], ensure_ascii=False)
            self.assertIn("den kunstigste", l_comp, loc)

    def test_v2_translator_emits_af_og_til_and_et_hus(self):
        self.assertIsNotNone(shutil.which("node"))
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const bundle = JSON.parse(fs.readFileSync('./learner-site/data/v2-translation.json', 'utf8'));
const v2t = require('./learner-site/v2-translator.js');
const tr = v2t.createTranslator(bundle);

const r1 = tr.translate({ sourceLanguage: 'sv', text: 'Ibland sover jag.', mode: 'controlled' });
assert.equal(r1.text, 'Af og til sover jeg.', JSON.stringify(r1));
const r2 = tr.translate({ sourceLanguage: 'sv', text: 'Jag bor i ett hus.', mode: 'controlled' });
assert.equal(r2.text, 'Jeg bor i et hus.', JSON.stringify(r2));
const r3 = tr.translate({ sourceLanguage: 'nb', text: 'Av og til sover jeg.', mode: 'controlled' });
assert.equal(r3.text, 'Af og til sover jeg.', JSON.stringify(r3));
const r4 = tr.translate({ sourceLanguage: 'da', text: 'Dette er en helt uunderstøttet sætning med tre ekstra bisætninger.', mode: 'controlled' });
assert.equal(r4.text, 'Dette er en helt uunderstøttet sætning med tre ekstra bisætninger.', JSON.stringify(r4));
"""
        result = subprocess.run(["node", "-e", script], cwd=ROOT, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


if __name__ == "__main__":
    unittest.main()
