#!/usr/bin/env python3
"""Verify additive packaging against real assets and a minimal existing site.

The fixture is a build-contract example, not evidence of translation quality.
"""
import json
from pathlib import Path
import tempfile
import unittest
import subprocess

from build_translation_site import (
    ASSETS, BASE_INDEX, BASE_MANIFEST, BuildError, ENGLISH_VOCABULARY, MANIFEST, ROOT,
    build, encoded, english_vocabulary, install_shell, sha, verify,
)

BASE_HTML = '''<!doctype html>
<html lang="en"><head><title>Fixture</title><script src="./search.js" defer></script>
<script src="./app.js" defer></script></head><body>
<a href="#main">Skip</a><header><a class="brand" href="#start">Unchanged brand</a>
<nav aria-label="Main navigation"><a href="#start">Overview</a><a href="#words">Wordlist</a></nav></header>
<main id="main">Original English &amp; content.</main><dialog id="word-dialog"></dialog>
<footer><a href="#about">About</a></footer></body></html>'''


class TranslationSiteTests(unittest.TestCase):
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

    def test_detects_modified_added_missing_files_and_index_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            base = self.fixture(temp)
            output = Path(temp) / "output"
            build(base, output)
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
        with self.assertRaisesRegex(BuildError, "already has locale"):
            install_shell(installed)
        with self.assertRaisesRegex(BuildError, "expected one"):
            install_shell(BASE_HTML.replace('<script src="./app.js" defer></script>', ""))


if __name__ == "__main__":
    unittest.main()
