#!/usr/bin/env python3
"""Expand the published Piper lesson batch and refresh the source-language references."""
from __future__ import annotations

import argparse
from array import array
import hashlib
from importlib.metadata import version
import io
import json
from pathlib import Path
import sys
import wave

import onnxruntime
from piper import PiperVoice, SynthesisConfig

from lesson_pronunciation import EXAMPLE_SEPARATOR, ORIGINAL_READINGS, illustrative_examples

VOICES = {
    "no": {
        "name": "Norwegian Talesyntese medium",
        "revision": "6b9cfaacb4fb2e02a9621227e3c1a48bec9710c3",
        "path": "no/no_NO/talesyntese/medium",
        "model_sha256": "f5f33d4e2a67cbef7cc5bab6d4b773a815e6a5cb02438509ea9b7493696f539f",
        "config_sha256": "48a75caac2cd2515e85aa4bc3fbf6c2c5f3b663b811291ca0a71628a51b05865",
    },
    "da": {
        "name": "Danish Talesyntese medium",
        "revision": "a2a2ad2739cb8a08e4fca97d6d08cd635d8333b7",
        "path": "da/da_DK/talesyntese/medium",
        "model_sha256": "b9271efd25f7b8494bbd28d48dd675c8c119daa284f3ee488008935f515f1241",
        "config_sha256": "89fe13bd251406cc0088570d103ea7ac35823211d8466faf913268ab8506f41b",
        "use_scope": "Noncommercial speech-synthesis research comparison",
        "base_data_terms": "https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html",
    },
    "sv": {
        "name": "Swedish NST medium",
        "revision": "a2a2ad2739cb8a08e4fca97d6d08cd635d8333b7",
        "path": "sv/sv_SE/nst/medium",
        "model_sha256": "df011f56825a59dd1efc080c38a65a1ef70407e60f63050e9246f43a3d7e471e",
        "config_sha256": "d45dd74cbb4eca58694bf04a97e243044092476f28a55ae26424f0653086980a",
    },
}

def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_voice(model, language):
    config = model.with_suffix(".onnx.json")
    pins = VOICES[language]
    if (sha(model.read_bytes()), sha(config.read_bytes())) != (pins["model_sha256"], pins["config_sha256"]):
        raise ValueError(f"Unexpected {language} voice or config bytes")
    onnxruntime.set_seed(20261201)
    return PiperVoice.load(model, config)


def render(voice, text):
    groups = voice.phonemize(text)
    if not groups or any(set(group) - voice.config.phoneme_id_map.keys() for group in groups):
        raise ValueError(f"Empty or unsupported phoneme stream for {text!r}")
    output = io.BytesIO()
    with wave.open(output, "wb") as recording:
        voice.synthesize_wav(text, recording, syn_config=SynthesisConfig(volume=0.85))
    output.seek(0)
    with wave.open(output, "rb") as recording:
        if (recording.getnchannels(), recording.getsampwidth(), recording.getframerate()) != (1, 2, 22050):
            raise ValueError(f"Unexpected WAV format for {text!r}")
        samples = array("h", recording.readframes(recording.getnframes()))
    if sys.byteorder != "little":
        samples.byteswap()
    peak = max(map(abs, samples), default=0)
    if not 100 < peak < 32767:
        raise ValueError(f"Silent or clipped WAV for {text!r}")
    return output.getvalue()


def metadata(site, filename, audio):
    (site / "media" / filename).write_bytes(audio)
    return {"file": filename, "audio_url": f"./media/{filename}", "sha256": sha(audio), "bytes": len(audio)}


def expand_lessons(site, voice):
    source = site / "lessons-0.2.json"
    manifest_path = site / "lesson-audio-manifest.json"
    index_path = site / "lesson-pronunciation-index.json"
    manifest, index = load(manifest_path), load(index_path)
    if sha(source.read_bytes()) != manifest["lesson_source_sha256"]:
        raise ValueError("Lesson source changed")
    clips = {(row["lesson_id"], row["example_text"]): row for row in manifest["clips"]}
    rows = {(row["lesson_id"], row["example_text"]): row for row in index["examples"]}
    rendered = {}
    for key, filename in illustrative_examples(load(source)).items():
        lesson, text = key
        if key not in ORIGINAL_READINGS:
            if filename not in rendered:
                # Each delimiter separates complete authored sentences. Never speak the delimiter.
                rendered[filename] = render(voice, " ".join(EXAMPLE_SEPARATOR.split(text)))
            clips[key] = {"lesson_id": lesson, "example_text": text,
                          **metadata(site, filename, rendered[filename])}
        clip = clips[key]
        row = rows.setdefault(key, {"lesson_id": lesson, "example_text": text, "words": []})
        row["example_audio"] = {"audio_url": clip["audio_url"], "sha256": clip["sha256"],
                                "status": "illustrative_synthetic_reading"}
    manifest["clips"] = list(clips.values())
    manifest["evidence"] = ("Illustrative synthetic readings. Additional clips read the authored spelling "
                            "using Norwegian Piper. Sentence pronunciation is unverified.")
    index["examples"] = list(rows.values())
    index["provenance"]["note"] = "Unverified draft word IPA and illustrative synthetic Norwegian-voice sentence readings."
    save(manifest_path, manifest)
    save(index_path, index)
    print(f"{len(clips)} lesson example readings, {len(rendered)} new distinct WAVs")


def refresh_references(site, voices):
    path = site / "data/pronunciation.json"
    pronunciation = load(path)
    legacy_path = site / "downloads/native-reference-manifest.json"
    original = load(legacy_path)["records"]
    source_files = {(row["language"], row["text"]): Path(row["filename"]).name for row in original}
    records = []
    for row in pronunciation["examples"]:
        lang, text = row.get("language"), row.get("form")
        if row.get("scope") != "native_reference_control" or lang not in voices:
            continue
        filename = source_files[lang, text].removesuffix(".wav") + "-piper-v1.wav"
        record = metadata(site, filename, render(voices[lang], text))
        row["audio_url"] = record["audio_url"]
        row["description"] = (f"Piper 1.8.0, {VOICES[lang]['name']}. "
                              "Synthetic source-language comparison; pronunciation is unreviewed.")
        records.append({"language": lang, "text": text, **record})
    if len(records) != 12:
        raise ValueError("Expected twelve source-language comparison clips")
    manifest = {
        "schema": "skandisk_piper_reference_audio_v1", "engine": "Piper 1.8.0",
        "source_manifest_sha256": sha(legacy_path.read_bytes()), "voices": VOICES, "clips": records,
    }
    save(path, pronunciation)
    save(site / "downloads/piper-reference-manifest.json", manifest)
    print(f"{len(records)} Piper comparison clips")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path("learner-site"))
    parser.add_argument("--norwegian-model", type=Path, required=True)
    parser.add_argument("--swedish-model", type=Path, required=True)
    parser.add_argument("--danish-model", type=Path, required=True)
    args = parser.parse_args()
    if (version("piper-tts"), version("onnxruntime")) != ("1.8.0", "1.32.0"):
        raise ValueError("Use the pinned Piper pronunciation runtime")
    norwegian = load_voice(args.norwegian_model, "no")
    expand_lessons(args.site, norwegian)
    refresh_references(args.site, {
        "no": norwegian,
        "sv": load_voice(args.swedish_model, "sv"),
        "da": load_voice(args.danish_model, "da"),
    })


if __name__ == "__main__":
    main()
