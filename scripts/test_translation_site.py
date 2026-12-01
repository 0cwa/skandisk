#!/usr/bin/env python3
"""Verify additive packaging against real assets and a minimal existing site.

The fixture is a build-contract example, not evidence of translation quality.
"""
import json
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
import subprocess
import wave
from zipfile import ZIP_DEFLATED, ZipFile

from build_translation_site import (
    ASSETS, BASE_INDEX, BASE_MANIFEST, BuildError, ENGLISH_VOCABULARY, MANIFEST, ROOT, SOURCE_FORM_COMPARISONS,
    build, encoded, english_vocabulary, install_shell, sha, source_form_comparisons, verify,
)

BASE_HTML = '''<!doctype html>
<html lang="en"><head><title>Fixture</title><script src="./search.js" defer></script>
<script src="./app.js" defer></script></head><body>
<a href="#main">Skip</a><header><a class="brand" href="#start">Unchanged brand</a>
<nav aria-label="Main navigation"><a href="#start">Overview</a><a href="#words">Wordlist</a></nav></header>
<main id="main">Original English &amp; content.</main><dialog id="word-dialog"></dialog>
<footer><a href="#about">About</a></footer></body></html>'''


class TranslationSiteTests(unittest.TestCase):
    def test_source_form_comparison_binds_successor_candidate_and_selected_citation_sense(self):
        edition_id = "fixture-successor"
        candidate = {
            "candidate_id": "usl02_core_sleep", "form": "sove",
            "evidence_refs": [
                {"country": "da", "sense_id": "sense-21077374", "native_form": "sove", "relation": "selected"},
                {"country": "da", "sense_id": "parallel-sense", "native_form": "sove", "relation": "selected"},
                {"country": "no", "sense_id": "bmdef:55740:2", "native_form": "sove", "relation": "selected"},
                {"country": "sv", "sense_id": "sova..1", "native_form": "sova", "relation": "unresolved"},
            ],
        }
        curriculum = {"edition_id": edition_id, "edition_binding": "successor", "entries": [candidate]}
        danish = {"id": "valid", "kind": "lexical_candidate", "candidate_id": candidate["candidate_id"],
                  "source_language": "da", "source_text": "sove", "target_text": "sove",
                  "source_slot": "citation", "target_slot": "citation",
                  "source_refs": [{"source_sense_id": "sense-21077374"}]}
        swedish = {**danish, "id": "unselected", "source_language": "sv", "source_text": "sova",
                   "source_refs": [{"source_sense_id": "sova..1"}]}
        parallel = {**danish, "id": "parallel", "source_refs": [{"source_sense_id": "parallel-sense"}]}
        mappings = [danish, danish, parallel, swedish]
        for key, value in {
            "candidate_id": "different", "target_text": "sov", "target_slot": "past",
            "source_slot": "past", "source_text": "sov", "source_refs": [{"source_sense_id": "different"}],
        }.items():
            mappings.append({**danish, "id": key, key: value})
        expected = {"schema": "skandisk_source_form_comparisons_v1", "edition_id": edition_id,
                    "entries": [{"candidate_id": candidate["candidate_id"], "target_form": "sove",
                                 "language": "da", "form": "sove", "slot": "citation",
                                 "witness_ids": ["parallel", "valid"]}]}
        self.assertEqual(json.loads(source_form_comparisons(curriculum, mappings)), expected)
        self.assertEqual(source_form_comparisons(curriculum, mappings),
                         source_form_comparisons(curriculum, list(reversed(mappings))))
        for overrides in ({"edition_binding": "historical"}, {"entries": []}):
            self.assertEqual(json.loads(source_form_comparisons({**curriculum, **overrides}, mappings))["entries"], [])

    def test_real_bror_comparison_uses_each_selected_public_sense_and_citation_witness(self):
        source = ROOT / "release-data/successor-preview/curriculum-5b58178b30f22809b3dd25846ab3d77c0308ad64f24a20c6e30bd0f7035cdcf7.json"
        public_entries = json.loads(source.read_bytes())["entries"]
        candidate_id = "usc11_589733b980b64cdb87725ad9"
        candidate = next(row for row in public_entries if row["candidate_id"] == candidate_id)
        mappings = json.loads((ROOT / "learner-site/data/translation.json").read_bytes())["mappings"]
        curriculum = {"edition_id": "public-preview-fixture", "edition_binding": "successor",
                      "entries": [candidate]}

        rows = json.loads(source_form_comparisons(curriculum, mappings))["entries"]

        self.assertEqual([(row["language"], row["form"]) for row in rows],
                         [("da", "bror"), ("nb", "bror"), ("sv", "bror")])
        for row in rows:
            self.assertTrue(row["witness_ids"])
            selected_senses = {
                ref.get("source_sense_id") or ref.get("sense_id") for ref in candidate["evidence_refs"]
                if (ref.get("selected") is True or ref.get("relation") == "selected")
                and ("nb" if ref.get("country") == "no" else ref.get("country")) == row["language"]
            }
            witnesses = [mapping for mapping in mappings if mapping["id"] in row["witness_ids"]]
            self.assertTrue(witnesses)
            self.assertTrue(all(mapping["source_slot"] == mapping["target_slot"] == "citation"
                                and mapping["source_text"] == row["form"]
                                and any(ref.get("source_sense_id") in selected_senses
                                        for ref in mapping["source_refs"])
                                for mapping in witnesses))

    @staticmethod
    def wav(payload=b"fixture"):
        output = BytesIO()
        with wave.open(output, "wb") as sample:
            sample.setnchannels(1)
            sample.setsampwidth(1)
            sample.setframerate(8000)
            sample.writeframes(payload)
        return output.getvalue()

    def make_audio_apkg(self, path, files, *, payload_suffix=b""):
        mapping = {str(index): name for index, name in enumerate(files)}
        with ZipFile(path, "w", ZIP_DEFLATED) as archive:
            archive.writestr("media", json.dumps(mapping))
            for index, name in enumerate(files):
                archive.writestr(str(index), self.wav(name.encode() + payload_suffix))
        return path

    def test_english_word_lookup_preserves_unresolved_input(self):
        curriculum = json.loads((ROOT / "learner-site/data/curriculum.json").read_bytes())
        vocabulary = english_vocabulary(curriculum, ROOT)
        subprocess.run(["node", "-e", r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const api = require('./learner-site/translation.js');
const bundle = require('./learner-site/data/translation.json');
const glossary = JSON.parse(fs.readFileSync(0)).entries;
const translator = api.createTranslator(bundle, {englishVocabulary:glossary});
const lookup = text => translator.translate({sourceLanguage:'en', text});
assert.equal(lookup('bread, water, sleep').text, 'brød, vann, sove');
assert.equal(lookup('to  buy').text, 'køpa');
assert.equal(lookup('bread qzxwunknown').status, 'partial');
assert.equal(lookup('bread qzxwunknown').text, 'brød qzxwunknown');
const ambiguous = lookup('you');
assert.equal(ambiguous.text, 'you');
assert.equal(ambiguous.status, 'ambiguous');
assert.ok(ambiguous.segments[0].candidates.some(candidate => candidate.target_text === 'ni'));
assert.ok(ambiguous.segments[0].candidates.some(candidate => candidate.target_text === 'du'));
assert.throws(() => translator.translate({sourceLanguage:'en', text:'I sleep.', mode:'controlled'}),
  error => error.code === 'invalid_request');
"""], cwd=ROOT, check=True, input=vocabulary)

    def fixture(self, parent):
        base = Path(parent) / "base"
        (base / "data").mkdir(parents=True)
        (base / "downloads").mkdir()
        (base / "index.html").write_text(BASE_HTML, encoding="utf-8")
        (base / "app.js").write_bytes(b"// unchanged application\n")
        (base / "search.js").write_bytes(b"// unchanged search\n")
        (base / "styles.css").write_bytes(b"body {color: black}\n")
        (base / "data/curriculum.json").write_bytes(encoded({"edition": "fixture", "entries": [{"candidate_id": "kept"}]}))
        (base / "downloads/wordlist.tsv").write_bytes("form\tmeaning\nø\tfixture\n".encode())
        original_manifest = encoded({"schema": "fixture_base_site", "files": {"index.html": sha(BASE_HTML.encode())}})
        (base / MANIFEST).write_bytes(original_manifest)
        return base

    def test_packages_real_assets_and_preserves_course_and_base_receipts(self):
        with tempfile.TemporaryDirectory() as temp:
            base = self.fixture(temp)
            original = {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file()}
            output = Path(temp) / "output"
            manifest = build(base, output)
            self.assertEqual(manifest["base"]["edition"], "fixture")
            self.assertEqual(manifest["base"]["inventory_entries"], 1)
            self.assertFalse(manifest["capabilities"]["general_sentence_translation"])
            self.assertFalse(manifest["capabilities"]["full_site_content_localized"])
            self.assertEqual(manifest["capabilities"]["translation_modes"], ["lexical", "controlled"])
            self.assertIn("en", manifest["capabilities"]["word_lookup_languages"])
            self.assertTrue((output / ENGLISH_VOCABULARY).is_file())
            self.assertTrue(manifest["capabilities"]["whole_sentence_abstention"])
            scope = manifest["controlled_clause_scope"]
            self.assertEqual(scope["predicates"], ["usl02_core_eat", "usl02_core_sleep"])
            self.assertEqual(scope["finite_slots_by_language"], {
                "sv": ["past", "present"], "da": ["past", "present"], "nb": ["past", "present"],
            })
            self.assertEqual(scope["predicate_bindings"], 8)
            for name, payload in original.items():
                self.assertEqual((base / name).read_bytes(), payload)
                location = manifest["base"]["relocations"].get(name, name)
                self.assertEqual((output / location).read_bytes(), payload)
            for name in ASSETS:
                self.assertEqual((output / name).read_bytes(), (ROOT / "learner-site" / name).read_bytes())
            self.assertEqual((output / BASE_INDEX).read_bytes(), original["index.html"])
            self.assertEqual((output / BASE_MANIFEST).read_bytes(), original[MANIFEST])
            self.assertEqual((output / "index.html").read_text(), install_shell(BASE_HTML))
            self.assertEqual(verify(output), manifest)

    def test_accepts_existing_localization_script_without_duplicating_it(self):
        localized = BASE_HTML.replace(
            '<script src="./app.js" defer></script>',
            '<script src="./localization.js" defer></script>\n<script src="./app.js" defer></script>',
        )
        installed = install_shell(localized)
        self.assertEqual(installed.count('src="./localization.js"'), 1)
        self.assertEqual(installed.count('data-locale-selector'), 1)

    def test_does_not_duplicate_existing_locale_controls(self):
        localized = BASE_HTML.replace(
            '<script src="./app.js" defer></script>',
            '<script src="./localization.js" defer></script>\n<script src="./app.js" defer></script>',
        ).replace('</header>', '<select data-locale-selector></select></header>')
        installed = install_shell(localized)
        self.assertEqual(installed.count('data-locale-selector'), 1)

    def test_audio_is_extracted_before_manifest_and_bound_to_exact_apkg(self):
        with tempfile.TemporaryDirectory() as temp:
            base = self.fixture(temp)
            (base / "media").mkdir()
            baseline = self.wav(b"baseline")
            (base / "media/baseline.wav").write_bytes(baseline)
            (base / "data/curriculum.json").write_bytes(encoded({"edition": "fixture", "entries": [
                {"candidate_id": "one", "form": "one", "audio_filename": "one.wav",
                 "audio_url": "./media/one.wav"},
                {"candidate_id": "two", "form": "two", "audio_filename": "two.wav"},
            ]}))
            apkg = self.make_audio_apkg(Path(temp) / "audio.apkg", ["one.wav", "two.wav"])
            output = Path(temp) / "output"

            manifest = build(base, output, audio_apkg=apkg)

            self.assertEqual(manifest["learner_audio"]["referenced_wav_files"], 2)
            self.assertEqual(manifest["learner_audio"]["written_wav_files"], 2)
            self.assertEqual((output / "media/one.wav").read_bytes(), self.wav(b"one.wav"))
            self.assertEqual((output / "media/two.wav").read_bytes(), self.wav(b"two.wav"))
            self.assertEqual((output / "media/baseline.wav").read_bytes(), baseline)
            with self.assertRaisesRegex(BuildError, "requires the exact APKG audio input"):
                verify(output)
            self.assertEqual(verify(output, audio_apkg=apkg), manifest)

            changed = self.make_audio_apkg(Path(temp) / "changed.apkg", ["one.wav", "two.wav"],
                                            payload_suffix=b"changed")
            with self.assertRaisesRegex(BuildError, "input hash differs"):
                verify(output, audio_apkg=changed)

    def test_successor_overlay_keeps_frozen_translation_curriculum_and_vocabulary(self):
        with tempfile.TemporaryDirectory() as temp:
            base = self.fixture(temp)
            successor = Path(temp) / "successor-curriculum.json"
            lineage = Path(temp) / "lineage.json"
            successor_value = {
                "schema": "uscan_successor_anki_curriculum_0_1",
                "edition": "machine-recommended-0.2", "edition_id": "fixture-successor",
                "edition_status": "preview", "edition_binding": "successor",
                "lineage_path": "./data/lineage.json",
                "entries": [{"candidate_id": "new", "form": "vatn", "pos": "NOUN",
                             "english_gloss": "water"}],
            }
            lineage_value = {"schema": "uscan_public_learner_lineage_0_1",
                             "counts": {"historical_unresolved": 20, "ambiguous_relations": 1},
                             "historical_unresolved": [{} for _ in range(20)],
                             "ambiguous_lineage": [{}]}
            successor.write_bytes(encoded(successor_value))
            lineage.write_bytes(encoded(lineage_value))
            output = Path(temp) / "output"
            manifest = build(base, output, successor_curriculum=successor, successor_lineage=lineage)
            self.assertEqual((output / "data/curriculum.json").read_bytes(), successor.read_bytes())
            self.assertEqual((output / "data/lineage.json").read_bytes(), lineage.read_bytes())
            self.assertEqual((output / "provenance/base-curriculum.json").read_bytes(),
                             (base / "data/curriculum.json").read_bytes())
            self.assertEqual(manifest["base"]["relocations"]["data/curriculum.json"],
                             "provenance/base-curriculum.json")
            frozen_vocab = english_vocabulary(json.loads((base / "data/curriculum.json").read_bytes()), ROOT)
            self.assertEqual((output / ENGLISH_VOCABULARY).read_bytes(), frozen_vocab)
            with self.assertRaisesRegex(BuildError, "exact successor"):
                verify(output)
            self.assertEqual(verify(output, successor_curriculum=successor,
                                    successor_lineage=lineage), manifest)

    def test_audio_closure_failure_prevents_site_manifest_creation(self):
        with tempfile.TemporaryDirectory() as temp:
            base = self.fixture(temp)
            (base / "data/curriculum.json").write_bytes(encoded({"edition": "fixture", "entries": [
                {"candidate_id": "one", "form": "one", "audio_filename": "one.wav"},
            ]}))
            apkg = self.make_audio_apkg(Path(temp) / "extra.apkg", ["one.wav", "out-of-scope.wav"])
            output = Path(temp) / "output"
            with self.assertRaisesRegex(BuildError, "outside the curriculum"):
                build(base, output, audio_apkg=apkg)
            self.assertFalse((output / MANIFEST).exists())

    def test_detects_modified_added_missing_files_and_index_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            base = self.fixture(temp)
            output = Path(temp) / "output"
            build(base, output)
            comparisons = output / SOURCE_FORM_COMPARISONS
            manifest_path = output / MANIFEST
            projection, site_manifest = comparisons.read_bytes(), manifest_path.read_bytes()
            comparisons.write_bytes(encoded({"entries": ["unexpected"]}))
            manifest = json.loads(site_manifest)
            manifest["files"][SOURCE_FORM_COMPARISONS] = sha(comparisons.read_bytes())
            manifest_path.write_bytes(encoded(manifest))
            with self.assertRaisesRegex(BuildError, "source-form comparison projection differs"):
                verify(output)
            comparisons.write_bytes(projection)
            manifest_path.write_bytes(site_manifest)
            wordlist = output / "downloads/wordlist.tsv"
            original = wordlist.read_bytes()
            wordlist.write_bytes(b"tampered")
            with self.assertRaisesRegex(BuildError, "hashes differ"):
                verify(output)
            wordlist.write_bytes(original)
            extra = output / "unexpected.txt"
            extra.write_text("untracked output")
            with self.assertRaisesRegex(BuildError, "closure"):
                verify(output)
            extra.unlink()
            target = output / "localization.js"
            asset = target.read_bytes()
            target.unlink()
            with self.assertRaisesRegex(BuildError, "closure"):
                verify(output)
            target.write_bytes(asset)
            # Even rebinding the output file hash cannot conceal an install
            # that no longer follows the canonical shell producer.
            index = output / "index.html"
            index.write_text(index.read_text().replace("./translation.html", "./wrong.html"))
            manifest = json.loads((output / MANIFEST).read_bytes())
            manifest["files"]["index.html"] = sha(index.read_bytes())
            (output / MANIFEST).write_bytes(encoded(manifest))
            with self.assertRaisesRegex(BuildError, "exact replay"):
                verify(output)

    def test_refuses_reuse_recursive_output_and_conflicting_assets(self):
        with tempfile.TemporaryDirectory() as temp:
            base = self.fixture(temp)
            with self.assertRaisesRegex(BuildError, "fresh directory"):
                build(base, base / "inside")
            with self.assertRaisesRegex(BuildError, "fresh directory"):
                build(base, base)
            (base / "translation.js").write_text("old conflicting translator")
            with self.assertRaisesRegex(BuildError, "conflicting translation asset"):
                build(base, Path(temp) / "output")
            (base / "translation.js").unlink()
            output = Path(temp) / "output"
            build(base, output)
            with self.assertRaisesRegex(BuildError, "already packaged"):
                build(output, Path(temp) / "second")

    def test_manifest_cannot_promote_capability_or_inventory_claims(self):
        with tempfile.TemporaryDirectory() as temp:
            base = self.fixture(temp)
            output = Path(temp) / "output"
            build(base, output)
            receipt = output / MANIFEST
            original = receipt.read_bytes()
            for section, key, value in (
                ("base", "inventory_entries", 999999),
                ("base", "previously_audited_by_this_step", True),
                ("capabilities", "general_sentence_translation", True),
                ("capabilities", "full_site_content_localized", True),
                ("capabilities", "whole_sentence_abstention", False),
                ("controlled_clause_scope", "predicates", ["unlicensed_predicate"]),
                ("controlled_clause_scope", "finite_slots_by_language", {"sv": ["past", "present"]}),
                ("manifest_closure", "excluded", [MANIFEST, "index.html"]),
            ):
                manifest = json.loads(original)
                manifest[section][key] = value
                receipt.write_bytes(encoded(manifest))
                with self.assertRaises(BuildError, msg=f"{section}.{key}"):
                    verify(output)
            receipt.write_bytes(original)
            verify(output)

    def test_shell_hooks_preserve_exact_existing_app_seam_and_language_scopes(self):
        installed = install_shell(BASE_HTML)
        self.assertEqual(installed.count('<script src="./app.js" defer></script>'), 1)
        self.assertIn('<body>', installed)
        self.assertIn('<main id="main" lang="en">', installed)
        self.assertLess(installed.index('src="./localization.js"'), installed.index('src="./app.js"'))
        self.assertIn('<a class="brand" href="#start">Unchanged brand</a>', installed)
        self.assertIn('data-i18n="nav.words"', installed)
        self.assertIn('data-locale-href="./translation.html"', installed)
        self.assertIn('data-i18n-aria-label="locale.label"', installed)
        existing_localization = install_shell(installed)
        self.assertEqual(existing_localization.count('src="./localization.js"'), 1)
        self.assertEqual(existing_localization.count('data-locale-selector'), 1)
        with self.assertRaisesRegex(BuildError, "expected one"):
            install_shell(BASE_HTML.replace('<script src="./app.js" defer></script>', ""))


if __name__ == "__main__":
    unittest.main()
