#!/usr/bin/env python3
"""Permanent CI guard preventing untranslated UI or v2 content from shipping.

Verifies:
1. All 5 locales in learner-site/locales/catalog.json have 100% key coverage,
   exact source_sha256 bindings, zero stale 0.2 mixed-alphabet `ä` in Skandisk
   (`project`), and only allowlisted international cognates identical to English.
2. All 14 Skandisk v2 lessons (learner-site/lessons-v2.json) have 100%-complete
   non-null translations in locales/lessons/skandisk-v2/{project,sv,da,nb}.json
   with matching source_sha256 and zero verbatim English leaks.
3. All 6 v2 phonology rules and 33 IPA phoneme descriptions in
   learner-site/data/v2-pronunciation.json have 100%-complete translations in
   locales/v2-pronunciation/{project,sv,da,nb}.json with matching source_sha256.
4. All HTML entry pages load localization.js, preserve active locale across
   navigation via data-locale-href, and ship a locale selector.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "learner-site"
TARGET_LOCALES = ("project", "sv", "da", "nb")

# Exact international/Scandinavian cognates where English and Skandisk coincide.
ALLOWED_EN_EQ_PROJECT = frozenset({
    "learner.sounds.provisionalIpa",  # "IPA"
    "v2dict.colNatives",              # "SV / DA / NO"
    "v2dict.pos.ADV",                 # "Adverb"
})


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class V2LocalizationCompletenessTest(unittest.TestCase):
    def test_v2_lesson_and_pronunciation_locale_builders_check_clean(self):
        for script in ("scripts/build_v2_lesson_locales.py", "scripts/build_v2_pronunciation_locales.py"):
            result = subprocess.run(
                [sys.executable, str(ROOT / script), "--check"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, f"{script} --check failed:\n{result.stdout}\n{result.stderr}")

    def test_catalog_completeness_and_zero_english_or_mixed_alphabet_leaks(self):
        catalog = json.loads((SITE / "locales/catalog.json").read_text("utf-8"))
        locales = catalog["locales"]
        en_msgs = locales["en"]["messages"]
        self.assertGreaterEqual(len(en_msgs), 500)

        for loc in TARGET_LOCALES:
            msgs = locales[loc]["messages"]
            missing = sorted(set(en_msgs) - set(msgs))
            extra = sorted(set(msgs) - set(en_msgs))
            self.assertEqual(missing, [], f"{loc} missing catalog keys: {missing[:10]}")
            self.assertEqual(extra, [], f"{loc} has unknown catalog keys: {extra[:10]}")
            for key, entry in msgs.items():
                self.assertTrue(entry["text"].strip(), f"Empty text for {loc}/{key}")
                self.assertEqual(
                    entry["source_sha256"],
                    en_msgs[key]["source_sha256"],
                    f"Stale source_sha256 for {loc}/{key}",
                )

        # Skandisk (`project`) must not have stale 0.2 mixed-alphabet `ä` (outside explicit `å ä ö` mentions)
        # or untranslated English strings outside the small cognate allowlist.
        project_msgs = locales["project"]["messages"]
        mixed_alphabet = []
        english_leaks = []
        for key, en_entry in sorted(en_msgs.items()):
            pr_text = project_msgs[key]["text"]
            cleaned = re.sub(r"å\s*ä\s*ö", "", pr_text)
            if "ä" in cleaned or "Ä" in cleaned:
                mixed_alphabet.append((key, pr_text))
            if pr_text == en_entry["text"] and key not in ALLOWED_EN_EQ_PROJECT:
                english_leaks.append((key, pr_text))

        self.assertEqual(mixed_alphabet, [], f"Stale mixed-alphabet ä in Skandisk project locale: {mixed_alphabet}")
        self.assertEqual(english_leaks, [], f"Untranslated English strings in Skandisk project locale: {english_leaks}")

    def test_v2_dictionary_conflict_severity_and_status_label_coverage(self):
        catalog = json.loads((SITE / "locales/catalog.json").read_text("utf-8"))
        locales = catalog["locales"]
        en_msgs = locales["en"]["messages"]
        v2_dict = json.loads((SITE / "data/v2-dictionary.json").read_text("utf-8"))

        canonical_kinds = {
            "false_friend",
            "english_false_friend",
            "homograph",
            "internal_homograph",
            "near_homograph",
            "lookalike",
            "register",
        }
        canonical_severities = {"high", "medium", "low", "note"}
        canonical_labels = {"shared", "check", "learn:sv", "learn:da", "learn:no"}

        data_kinds = {cf["k"] for e in v2_dict["entries"] for cf in e.get("cf", []) if cf.get("k")}
        data_severities = {cf.get("s") or "note" for e in v2_dict["entries"] for cf in e.get("cf", [])}
        data_labels = {e["l"] for e in v2_dict["entries"] if e.get("l")}

        self.assertEqual(data_kinds - canonical_kinds, set(), f"Unknown conflict kinds in v2-dictionary.json: {data_kinds - canonical_kinds}")
        self.assertEqual(data_severities - canonical_severities, set(), f"Unknown severities in v2-dictionary.json: {data_severities - canonical_severities}")
        self.assertEqual(data_labels - canonical_labels, set(), f"Unknown status labels in v2-dictionary.json: {data_labels - canonical_labels}")

        required_keys = (
            [f"v2dict.conflictKind.{k}" for k in sorted(canonical_kinds | data_kinds)]
            + [f"v2dict.conflictSeverity.{s}" for s in sorted(canonical_severities | data_severities)]
            + [f"v2dict.label.{lbl.replace(':', '_')}" for lbl in sorted(canonical_labels | data_labels)]
            + ["v2dict.englishReferenceBadge", "v2dict.englishReferenceNotesHint"]
        )

        for key in required_keys:
            self.assertIn(key, en_msgs, f"Missing English key {key}")
            en_text = en_msgs[key]["text"]
            for loc in TARGET_LOCALES:
                self.assertIn(key, locales[loc]["messages"], f"Missing {loc}/{key}")
                tr_text = locales[loc]["messages"][key]["text"]
                self.assertTrue(tr_text.strip(), f"Empty {loc}/{key}")
                if loc == "project":
                    self.assertNotEqual(tr_text, en_text, f"Untranslated English leak in project/{key}: {tr_text}")
                    cleaned = re.sub(r"å\s*ä\s*ö", "", tr_text)
                    self.assertNotIn("ä", cleaned, f"Mixed-alphabet ä in project/{key}: {tr_text}")
                    self.assertNotIn("Ä", cleaned, f"Mixed-alphabet Ä in project/{key}: {tr_text}")

    def test_v2_lesson_locales_cover_all_14_lessons_with_zero_nulls_or_english_leaks(self):
        lessons_doc = json.loads((SITE / "lessons-v2.json").read_text("utf-8"))
        lessons = lessons_doc["lessons"]
        expected_sha = sha256_file(SITE / "lessons-v2.json")
        self.assertEqual(len(lessons), 14)

        for loc in TARGET_LOCALES:
            path = SITE / f"locales/lessons/skandisk-v2/{loc}.json"
            self.assertTrue(path.is_file(), f"Missing {path}")
            bundle = json.loads(path.read_text("utf-8"))
            self.assertEqual(bundle["edition"], "skandisk-v2")
            self.assertEqual(bundle["locale"], loc)
            self.assertEqual(bundle["source_sha256"], expected_sha)
            self.assertEqual(set(bundle["lessons"]), {lesson["id"] for lesson in lessons})

            for lesson in lessons:
                lid = lesson["id"]
                tr = bundle["lessons"][lid]
                for field in ("title", "summary"):
                    self.assertIsInstance(tr[field], str, f"{loc}/{lid}.{field} must be string")
                    self.assertTrue(tr[field].strip(), f"{loc}/{lid}.{field} is empty")
                    self.assertNotEqual(tr[field], lesson[field], f"{loc}/{lid}.{field} leaked English verbatim")
                self.assertEqual(len(tr["rules"]), len(lesson["rules"]), f"{loc}/{lid} rule count mismatch")
                for idx, (tr_rule, en_rule) in enumerate(zip(tr["rules"], lesson["rules"])):
                    self.assertIsInstance(tr_rule, str)
                    self.assertTrue(tr_rule.strip())
                    self.assertNotEqual(tr_rule, en_rule, f"{loc}/{lid}.rules[{idx}] leaked English verbatim")
                self.assertEqual(len(tr["examples"]), len(lesson["examples"]), f"{loc}/{lid} example count mismatch")
                for idx, (tr_ex, en_ex) in enumerate(zip(tr["examples"], lesson["examples"])):
                    for ex_field in ("translation", "note", "evidence_label"):
                        if en_ex.get(ex_field):
                            self.assertIsInstance(tr_ex.get(ex_field), str, f"{loc}/{lid}.examples[{idx}].{ex_field} missing")
                            self.assertTrue(tr_ex[ex_field].strip())
                tr_quiz = tr["quiz"]
                en_quiz = lesson["quiz"]
                self.assertIsInstance(tr_quiz["question"], str)
                self.assertNotEqual(tr_quiz["question"], en_quiz["question"], f"{loc}/{lid}.quiz.question leaked English")
                self.assertIsInstance(tr_quiz["explanation"], str)
                self.assertNotEqual(tr_quiz["explanation"], en_quiz["explanation"], f"{loc}/{lid}.quiz.explanation leaked English")
                self.assertEqual(len(tr_quiz["options"]), len(en_quiz["options"]))
                for opt in tr_quiz["options"]:
                    self.assertIsInstance(opt, str)
                    self.assertTrue(opt.strip())

    def test_v2_pronunciation_locales_cover_all_rules_and_phonemes(self):
        guide = json.loads((SITE / "data/v2-pronunciation.json").read_text("utf-8"))
        expected_sha = sha256_file(SITE / "data/v2-pronunciation.json")
        rule_ids = {r["id"] for r in guide["rules"]}
        ipas = {c["ipa"] for c in guide["categories"]}
        self.assertEqual(len(rule_ids), 6)
        self.assertEqual(len(ipas), 33)

        for loc in TARGET_LOCALES:
            path = SITE / f"locales/v2-pronunciation/{loc}.json"
            self.assertTrue(path.is_file(), f"Missing {path}")
            bundle = json.loads(path.read_text("utf-8"))
            self.assertEqual(bundle["locale"], loc)
            self.assertEqual(bundle["source_sha256"], expected_sha)
            self.assertNotEqual(bundle["claim_boundary"], guide["claim_boundary"])
            self.assertEqual(set(bundle["rules"]), rule_ids)
            for rule in guide["rules"]:
                tr = bundle["rules"][rule["id"]]
                self.assertNotEqual(tr["title"], rule["title"], f"{loc} pronunciation rule {rule['id']} title leaked English")
                self.assertNotEqual(tr["rule"], rule["rule"], f"{loc} pronunciation rule {rule['id']} body leaked English")
            self.assertEqual(set(bundle["categories"]), ipas)
            for cat in guide["categories"]:
                tr = bundle["categories"][cat["ipa"]]
                self.assertTrue(tr["plain_name"].strip())
                self.assertNotEqual(tr["how_to_make"], cat["how_to_make"])
                if cat.get("common_confusion"):
                    self.assertNotEqual(tr["common_confusion"], cat["common_confusion"])

    def test_entry_pages_wire_localization_and_cross_page_locale_links(self):
        index_html = (SITE / "index.html").read_text("utf-8")
        dict_html = (SITE / "dictionary.html").read_text("utf-8")
        trans_html = (SITE / "translation.html").read_text("utf-8")

        for name, html in (("index.html", index_html), ("dictionary.html", dict_html), ("translation.html", trans_html)):
            self.assertIn('src="./localization.js"', html, f"{name} must load localization.js")

        for name, html in (("dictionary.html", dict_html), ("translation.html", trans_html)):
            self.assertIn("data-locale-selector", html, f"{name} must include a locale selector")
            self.assertIn("data-i18n-title=", html, f"{name} must localize <title>")

        self.assertIn('data-locale-href="./dictionary.html"', index_html)
        self.assertIn('data-locale-href="./dictionary.html"', trans_html)
        self.assertIn('data-locale-href="./translation.html"', dict_html)
        self.assertIn('data-locale-href="./index.html#start"', dict_html)

        # Ensure app.js never re-introduces the skandisk-v2 localization skip
        app_js = (SITE / "app.js").read_text("utf-8")
        self.assertNotIn("state.lessonMeta.edition !== 'skandisk-v2'", app_js)
        self.assertIn("./locales/lessons/skandisk-v2/${locale}.json", app_js)
        self.assertIn("./locales/v2-pronunciation/${locale}.json", app_js)


if __name__ == "__main__":
    unittest.main()
