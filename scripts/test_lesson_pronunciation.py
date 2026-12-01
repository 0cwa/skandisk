#!/usr/bin/env python3
"""Packaging checks for the versioned lesson pronunciation index."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_translation_site import BuildError, check_lesson_pronunciation
from lesson_pronunciation import INDEX_NAME, SOURCE_PATH, LessonPronunciationError, illustrative_examples, validate_site


class LessonPronunciationTests(unittest.TestCase):
    def setUp(self):
        self._prepare()

    def _prepare(self):
        if hasattr(self, "temp"):
            self.temp.cleanup()
        self.temp = tempfile.TemporaryDirectory()
        self.site = Path(self.temp.name)
        self.lessons = json.loads((ROOT / "learner-site/lessons-0.2.json").read_bytes())
        self.curriculum = json.loads((ROOT / "release-data/successor-preview/curriculum-5b58178b30f22809b3dd25846ab3d77c0308ad64f24a20c6e30bd0f7035cdcf7.json").read_bytes())
        self.index = json.loads((ROOT / "learner-site/lesson-pronunciation-index.json").read_bytes())
        self.audio = {}
        referenced = {ref["candidate_id"] for row in self.index["examples"] for ref in row["words"]}
        entries = [entry for entry in self.curriculum["entries"] if entry["candidate_id"] in referenced]
        self.curriculum["entries"] = entries
        (self.site / "data").mkdir()
        (self.site / "media").mkdir()
        (self.site / "lessons-0.2.json").write_bytes(json.dumps(self.lessons).encode())
        for entry in entries:
            filename = entry["audio_filename"]
            self.audio[filename] = ("fixture audio: " + filename).encode()
            (self.site / "media" / filename).write_bytes(self.audio[filename])
        for row in self.index["examples"]:
            for ref in row["words"]:
                filename = next(e["audio_filename"] for e in entries if e["candidate_id"] == ref["candidate_id"])
                ref["audio_sha256"] = hashlib.sha256(self.audio[filename]).hexdigest()
        public_manifest = ROOT / "learner-site/lesson-audio-manifest.json"
        if public_manifest.is_file():
            example_manifest = json.loads(public_manifest.read_bytes())
            example_manifest["lesson_source_sha256"] = hashlib.sha256(
                (self.site / "lessons-0.2.json").read_bytes()).hexdigest()
            (self.site / "lesson-audio-manifest.json").write_text(
                json.dumps(example_manifest), encoding="utf-8")
            for clip in example_manifest["clips"]:
                shutil.copyfile(ROOT / "learner-site/media" / clip["file"],
                                self.site / "media" / clip["file"])
        self.write()

    def tearDown(self):
        self.temp.cleanup()

    def write(self):
        curriculum_bytes = json.dumps(self.curriculum).encode()
        self.index["provenance"]["source_sha256"] = hashlib.sha256(curriculum_bytes).hexdigest()
        (self.site / "data/curriculum.json").write_bytes(curriculum_bytes)
        (self.site / "lesson-pronunciation-index.json").write_text(json.dumps(self.index), encoding="utf-8")

    def test_current_word_references_and_empty_optional_index_are_valid(self):
        self.assertEqual(validate_site(self.site), {"examples": 42, "word_references": 8,
                                                     "illustrative_sentence_audio": 42})
        self.assertEqual({
            row["example_text"]: [ref["candidate_id"] for ref in row["words"]]
            for row in self.index["examples"] if row["words"]
        }, {
            "Hej! Jeg er Anna.": ["usl02_core_hello", "pronoun.1sg.subject:jeg", "copula.present:er"],
            "Du er Anna.": ["pronoun.2sg.subject:du", "copula.present:er"],
            "Ni er Anna og Lars.": ["pronoun.2pl.subject:ni", "copula.present:er", "coordination:og"],
        })
        self.index["examples"] = []
        (self.site / "lesson-audio-manifest.json").unlink(missing_ok=True)
        self.write()
        self.assertEqual(validate_site(self.site), {"examples": 0, "word_references": 0,
                                                     "illustrative_sentence_audio": 0})

    def test_complete_sentences_exclude_vocabulary_and_templates(self):
        examples = illustrative_examples(self.lessons)
        self.assertIn(("questions-negation", "Har du en bok? — Nej."), examples)
        self.assertNotIn(("first-words", "ni / nio"), examples)
        self.assertNotIn(("numbers", "21."), examples)
        self.assertNotIn(("verbs-time", "har + [supported perfect participle]"), examples)
        self.assertEqual(examples["simple-clauses", "Jeg bor i et hus."],
                         examples["verb-second", "Jeg bor i et hus."])

    def test_missing_manifest_clip_is_rejected(self):
        path = self.site / "lesson-audio-manifest.json"
        manifest = json.loads(path.read_bytes())
        manifest["clips"].pop()
        path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(LessonPronunciationError, "coverage is incomplete"):
            validate_site(self.site)

    def test_published_successor_requires_the_exact_source_index(self):
        (self.site / INDEX_NAME).unlink()
        with self.assertRaisesRegex(BuildError, "index differs from release source"):
            check_lesson_pronunciation(self.site, ROOT, ROOT / SOURCE_PATH)
        self.write()
        with self.assertRaisesRegex(BuildError, "index differs from release source"):
            check_lesson_pronunciation(self.site, ROOT, ROOT / SOURCE_PATH)

    def test_stale_lesson_id_and_example_text_are_rejected(self):
        self.index["examples"][0]["lesson_id"] = "removed-lesson"
        self.write()
        with self.assertRaisesRegex(LessonPronunciationError, "stale lesson ID"):
            validate_site(self.site)
        self.index["examples"][0]["lesson_id"] = "first-words"
        self.index["examples"][0]["example_text"] = "Hej! Jeg er Anna"
        self.write()
        with self.assertRaisesRegex(LessonPronunciationError, "stale example text"):
            validate_site(self.site)

    def test_stale_word_id_and_invalid_or_missing_audio_assets_are_rejected(self):
        self.index["examples"][0]["words"][0]["candidate_id"] = "old-word-id"
        self.write()
        with self.assertRaisesRegex(LessonPronunciationError, "stale word ID"):
            validate_site(self.site)
        self._prepare()
        self.index["examples"][0]["words"][0]["audio_sha256"] = "not-a-digest"
        self.write()
        with self.assertRaisesRegex(LessonPronunciationError, "digest is invalid"):
            validate_site(self.site)
        self._prepare()
        target = self.site / "media" / "uscan-5dfd9148f17c6f533654.wav"
        target.unlink()
        with self.assertRaisesRegex(LessonPronunciationError, "asset is missing"):
            validate_site(self.site)
        self._prepare()
        target = self.site / "media" / "uscan-5dfd9148f17c6f533654.wav"
        target.write_bytes(b"different audio")
        with self.assertRaisesRegex(LessonPronunciationError, "digest mismatch"):
            validate_site(self.site)

    def test_exact_word_boundary_and_sentence_recording_hold(self):
        # “er” must not pass by matching an embedded fragment such as “per”.
        self._prepare()
        next(entry for entry in self.curriculum["entries"]
             if entry["candidate_id"] == "copula.present:er")["form"] = "per"
        self.write()
        with self.assertRaisesRegex(LessonPronunciationError, "not an exact span"):
            validate_site(self.site)
        self._prepare()
        clip = b"reviewed lesson recording fixture"
        audio_path = "lesson-audio/first-words-hello.wav"
        (self.site / "lesson-audio").mkdir()
        (self.site / audio_path).write_bytes(clip)
        self.index["examples"][0]["example_audio"] = {
            "ipa": "example IPA",
            "audio_path": audio_path,
            "audio_sha256": hashlib.sha256(clip).hexdigest(),
            "provenance": {"recording_type": "human", "source": "fixture evidence", "evidence_label": "Human recording · reviewed"},
        }
        self.write()
        with self.assertRaisesRegex(LessonPronunciationError, "sentence audio must use the explicit illustrative evidence label"):
            validate_site(self.site)


if __name__ == "__main__":
    unittest.main()
