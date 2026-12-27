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


if __name__ == "__main__":
    unittest.main()
