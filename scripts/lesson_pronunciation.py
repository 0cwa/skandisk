#!/usr/bin/env python3
"""Validate exact lesson examples linked to existing edition word audio."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import wave

INDEX_NAME = "lesson-pronunciation-index.json"
LESSONS_NAME = "lessons-0.2.json"
CURRICULUM_NAME = "data/curriculum.json"
SOURCE_PATH = "release-data/successor-preview/curriculum-5b58178b30f22809b3dd25846ab3d77c0308ad64f24a20c6e30bd0f7035cdcf7.json"
EXAMPLE_AUDIO_MANIFEST = "lesson-audio-manifest.json"
SCHEMA = "skandisk_lesson_pronunciation_index_v1"
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
SAFE_WAV = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.wav\Z", re.I)
ORIGINAL_READINGS = {
    ("first-words", "Hej! Jeg er Anna."): "lesson-L17-piper-v1.wav",
    ("first-words", "Du er Anna."): "lesson-L24-piper-v1.wav",
    ("first-words", "Ni er Anna og Lars."): "lesson-L31-piper-v1.wav",
    ("simple-clauses", "Jeg har en bok."): "lesson-L122-piper-v1.wav",
}
PIPER_MODEL_SHA256 = "f5f33d4e2a67cbef7cc5bab6d4b773a815e6a5cb02438509ea9b7493696f539f"
PIPER_CONFIG_SHA256 = "48a75caac2cd2515e85aa4bc3fbf6c2c5f3b663b811291ca0a71628a51b05865"


EXAMPLE_SEPARATOR = re.compile(r" (?:/|—|→) ")


def illustrative_examples(lessons: dict) -> dict[tuple[str, str], str]:
    """Select authored complete sentences and dialogues, excluding forms and templates."""
    examples = {}
    for lesson in lessons["lessons"]:
        for example in lesson["examples"]:
            text = example["form"]
            parts = EXAMPLE_SEPARATOR.split(text)
            if example.get("pattern") or not all(
                part[:1].isupper() and part.endswith((".", "!", "?")) for part in parts
            ):
                continue
            key = (lesson["id"], text)
            digest = hashlib.sha256(text.encode()).hexdigest()[:16]
            examples[key] = ORIGINAL_READINGS.get(key, f"lesson-piper-v2-{digest}.wav")
    return examples


class LessonPronunciationError(ValueError):
    pass


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise LessonPronunciationError(message)


def _json(path: Path) -> dict:
    try:
        value = json.loads(path.read_bytes())
    except (OSError, json.JSONDecodeError) as exc:
        raise LessonPronunciationError(f"missing or invalid JSON: {path.name}") from exc
    _require(isinstance(value, dict), f"{path.name} must be a JSON object")
    return value


def _asset(site: Path, relative_path: str) -> Path:
    path = site / relative_path
    current = path
    while current != site.parent:
        _require(not current.is_symlink(), "lesson pronunciation audio asset uses a symlink")
        if current == site:
            break
        current = current.parent
    _require(path.is_file(), "lesson pronunciation audio asset is missing")
    return path


def validate_site(site: Path) -> dict:
    """Check lesson IDs/text, stable word IDs, and each pinned media digest."""
    site = Path(site)
    lessons = _json(site / LESSONS_NAME)
    curriculum = _json(site / CURRICULUM_NAME)
    index = _json(site / INDEX_NAME)
    manifest_path = site / EXAMPLE_AUDIO_MANIFEST
    example_manifest = _json(manifest_path) if manifest_path.is_file() else None
    _require(lessons.get("edition") == "machine-recommended-0.2",
             "lesson pronunciation index requires Edition 0.2 lessons")
    _require(index.get("schema") == SCHEMA and index.get("version") == 1,
             "unsupported lesson pronunciation index schema or version")
    _require(index.get("edition") == lessons["edition"],
             "lesson pronunciation index edition mismatch")
    provenance = index.get("provenance")
    _require(isinstance(provenance, dict)
             and provenance.get("source") == SOURCE_PATH
             and provenance.get("source_sha256") == hashlib.sha256((site / CURRICULUM_NAME).read_bytes()).hexdigest()
             and provenance.get("scope") == "word-level and illustrative example synthetic audio",
             "lesson pronunciation index provenance is missing, stale, or out of scope")
    rows = index.get("examples")
    _require(isinstance(rows, list), "lesson pronunciation index examples must be a list")
    lessons_by_id = {lesson.get("id"): lesson for lesson in lessons.get("lessons", [])
                     if isinstance(lesson, dict)}
    words = {entry.get("candidate_id"): entry for entry in curriculum.get("entries", [])
             if isinstance(entry, dict) and isinstance(entry.get("candidate_id"), str)}
    clip_records = {}
    illustrative = illustrative_examples(lessons)
    if example_manifest is not None:
        _require(set(example_manifest) == {"schema", "scope", "lesson_source_sha256", "engine", "engine_version",
                                           "voice", "model_revision", "model_sha256", "config_sha256", "model_card",
                                           "evidence", "clips"},
                 "illustrative lesson audio manifest has invalid fields")
        _require(example_manifest.get("schema") == "skandisk_illustrative_lesson_audio_v1"
                 and example_manifest.get("scope") == "illustrative synthetic lesson readings only"
                 and example_manifest.get("lesson_source_sha256") == hashlib.sha256((site / LESSONS_NAME).read_bytes()).hexdigest()
                 and example_manifest.get("engine") == "Piper"
                 and example_manifest.get("engine_version") == "1.8.0"
                 and example_manifest.get("model_sha256") == PIPER_MODEL_SHA256
                 and example_manifest.get("config_sha256") == PIPER_CONFIG_SHA256,
                 "illustrative lesson audio provenance is stale or unsupported")
        _require(isinstance(example_manifest.get("clips"), list), "illustrative lesson audio clips are missing")
        for clip in example_manifest["clips"]:
            _require(isinstance(clip, dict)
                     and set(clip) == {"lesson_id", "example_text", "file", "audio_url", "sha256", "bytes"},
                     "illustrative lesson audio clip has invalid fields")
            key = (clip["lesson_id"], clip["example_text"])
            _require(key in illustrative and key not in clip_records
                     and clip["file"] == illustrative[key]
                     and clip["audio_url"] == "./media/" + clip["file"]
                     and isinstance(clip["sha256"], str) and SHA256.fullmatch(clip["sha256"])
                     and isinstance(clip["bytes"], int) and clip["bytes"] > 0,
                     "illustrative lesson audio clip does not match the approved scope")
            audio_path = _asset(site, "media/" + clip["file"])
            _require(audio_path.stat().st_size == clip["bytes"]
                     and hashlib.sha256(audio_path.read_bytes()).hexdigest() == clip["sha256"],
                     "illustrative lesson audio digest mismatch")
            try:
                with wave.open(str(audio_path), "rb") as audio:
                    _require(audio.getframerate() == 22050 and audio.getnchannels() == 1
                             and audio.getsampwidth() == 2 and audio.getnframes() > 0,
                             "illustrative lesson audio has an unsupported WAV format")
            except wave.Error as exc:
                raise LessonPronunciationError("illustrative lesson audio is not a WAV") from exc
            clip_records[key] = clip
        _require(clip_records.keys() == illustrative.keys(), "illustrative lesson audio coverage is incomplete")
    seen_examples: set[tuple[str, str]] = set()
    for row in rows:
        _require(isinstance(row, dict)
                 and set(row) == {"lesson_id", "example_text", "words", "example_audio"},
                 "lesson pronunciation example has invalid fields")
        lesson_id, example_text = row["lesson_id"], row["example_text"]
        _require(isinstance(lesson_id, str) and isinstance(example_text, str),
                 "lesson pronunciation example needs a lesson ID and exact source text")
        key = (lesson_id, example_text)
        _require(key not in seen_examples, "duplicate lesson pronunciation example")
        seen_examples.add(key)
        lesson = lessons_by_id.get(lesson_id)
        _require(lesson is not None, "lesson pronunciation index has a stale lesson ID")
        source_example = next((item for item in lesson.get("examples", [])
                               if item.get("form") == example_text), None)
        _require(source_example is not None and not source_example.get("pattern"),
                 "lesson pronunciation index has stale example text")
        refs = row["words"]
        _require(isinstance(refs, list), "lesson pronunciation example word references are invalid")
        example_audio = row["example_audio"]
        _require(not (not refs and example_audio is None), "lesson pronunciation example needs a word or sentence audio reference")
        seen_ids: set[str] = set()
        for ref in refs:
            _require(isinstance(ref, dict) and set(ref) == {"candidate_id", "audio_sha256"},
                     "lesson pronunciation word reference has invalid fields")
            candidate_id, digest = ref["candidate_id"], ref["audio_sha256"]
            _require(isinstance(candidate_id, str) and candidate_id not in seen_ids,
                     "lesson pronunciation word reference is duplicated or invalid")
            seen_ids.add(candidate_id)
            _require(isinstance(digest, str) and SHA256.fullmatch(digest),
                     "lesson pronunciation audio digest is invalid")
            word = words.get(candidate_id)
            _require(word is not None, "lesson pronunciation index has a stale word ID")
            form = word.get("form")
            _require(isinstance(form, str) and form and word.get("ipa_proposal"),
                     "lesson pronunciation word lacks a form or IPA proposal")
            _require(word.get("pronunciation_status") == "synthetic_approximation_unverified",
                     "lesson pronunciation word evidence label changed")
            _require(re.search(r"(?<![\w])" + re.escape(form) + r"(?![\w])",
                               example_text, flags=re.IGNORECASE) is not None,
                     "word pronunciation reference is not an exact span in the lesson example")
            filename = word.get("audio_filename")
            _require(isinstance(filename, str) and SAFE_WAV.fullmatch(filename)
                     and word.get("audio_url") == "./media/" + filename,
                     "lesson pronunciation word has an invalid audio asset path")
            audio_path = _asset(site, "media/" + filename)
            actual_digest = hashlib.sha256(audio_path.read_bytes()).hexdigest()
            _require(actual_digest == digest, "lesson pronunciation audio asset digest mismatch")
        if example_audio is not None:
            _require(isinstance(example_audio, dict)
                     and set(example_audio) == {"audio_url", "sha256", "status"}
                     and example_audio.get("status") == "illustrative_synthetic_reading",
                     "sentence audio must use the explicit illustrative evidence label")
            clip = clip_records.get(key)
            _require(clip is not None and example_audio == {
                "audio_url": clip["audio_url"], "sha256": clip["sha256"],
                "status": "illustrative_synthetic_reading"},
                "sentence audio does not match the approved illustrative clip")
    indexed_clips = {(row["lesson_id"], row["example_text"])
                     for row in rows if row["example_audio"] is not None}
    _require(indexed_clips == set(clip_records), "illustrative lesson audio manifest and index differ")
    return {"examples": len(rows), "word_references": sum(len(row["words"]) for row in rows),
            "illustrative_sentence_audio": len(indexed_clips)}
