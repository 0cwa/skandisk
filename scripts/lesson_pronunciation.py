#!/usr/bin/env python3
"""Validate exact lesson examples linked to existing edition word audio."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

INDEX_NAME = "lesson-pronunciation-index.json"
LESSONS_NAME = "lessons-0.2.json"
CURRICULUM_NAME = "data/curriculum.json"
SCHEMA = "skandisk_lesson_pronunciation_index_v1"
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
SAFE_WAV = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.wav\Z", re.I)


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
    _require(lessons.get("edition") == "machine-recommended-0.2",
             "lesson pronunciation index requires Edition 0.2 lessons")
    _require(index.get("schema") == SCHEMA and index.get("version") == 1,
             "unsupported lesson pronunciation index schema or version")
    _require(index.get("edition") == lessons["edition"],
             "lesson pronunciation index edition mismatch")
    provenance = index.get("provenance")
    _require(isinstance(provenance, dict)
             and provenance.get("source") == "release-data/successor-preview/curriculum-5b58178b30f22809b3dd25846ab3d77c0308ad64f24a20c6e30bd0f7035cdcf7.json"
             and provenance.get("source_sha256") == hashlib.sha256((site / CURRICULUM_NAME).read_bytes()).hexdigest()
             and provenance.get("scope") == "word-level synthetic audio only",
             "lesson pronunciation index provenance is missing, stale, or out of scope")
    rows = index.get("examples")
    _require(isinstance(rows, list), "lesson pronunciation index examples must be a list")
    lessons_by_id = {lesson.get("id"): lesson for lesson in lessons.get("lessons", [])
                     if isinstance(lesson, dict)}
    words = {entry.get("candidate_id"): entry for entry in curriculum.get("entries", [])
             if isinstance(entry, dict) and isinstance(entry.get("candidate_id"), str)}
    seen_examples: set[tuple[str, str]] = set()
    seen_example_assets: set[str] = set()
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
        _require(isinstance(refs, list) and refs, "lesson pronunciation example needs word references")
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
        example_audio = row["example_audio"]
        if example_audio is not None:
            _require(isinstance(example_audio, dict)
                     and set(example_audio) == {"ipa", "audio_path", "audio_sha256", "provenance"},
                     "whole-example audio has invalid fields")
            _require(isinstance(example_audio["ipa"], str) and example_audio["ipa"].strip(),
                     "whole-example audio needs an IPA transcription")
            audio_path = example_audio["audio_path"]
            _require(isinstance(audio_path, str) and audio_path.startswith("lesson-audio/")
                     and SAFE_WAV.fullmatch(audio_path.removeprefix("lesson-audio/")),
                     "whole-example audio must use a lesson-audio WAV path")
            _require(audio_path not in seen_example_assets, "whole-example audio asset is reused")
            seen_example_assets.add(audio_path)
            digest = example_audio["audio_sha256"]
            _require(isinstance(digest, str) and SHA256.fullmatch(digest),
                     "whole-example audio digest is invalid")
            metadata = example_audio["provenance"]
            _require(isinstance(metadata, dict)
                     and set(metadata) == {"recording_type", "source", "evidence_label"}
                     and metadata.get("recording_type") in {"human", "synthetic"}
                     and all(isinstance(metadata.get(key), str) and metadata[key].strip()
                             for key in ("source", "evidence_label")),
                     "whole-example audio provenance is invalid")
            asset = _asset(site, audio_path)
            _require(hashlib.sha256(asset.read_bytes()).hexdigest() == digest,
                     "whole-example audio asset digest mismatch")
    return {"examples": len(rows), "word_references": sum(len(row["words"]) for row in rows)}
