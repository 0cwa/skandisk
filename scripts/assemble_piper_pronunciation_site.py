#!/usr/bin/env python3
"""Install a verified scratch Piper batch into the public learner site."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil


LESSON_SOURCE_SHA256 = "0f49b6ae2db46caa19aec782f511381e42562f8648d51be164ce77f39cc61b49"
LESSON_CLIPS = {
    ("first-words", "Hej! Jeg er Anna."): ("L17.wav", "lesson-L17-piper-v1.wav"),
    ("first-words", "Du er Anna."): ("L24.wav", "lesson-L24-piper-v1.wav"),
    ("first-words", "Ni er Anna og Lars."): ("L31.wav", "lesson-L31-piper-v1.wav"),
    ("simple-clauses", "Jeg har en bok."): ("L122.wav", "lesson-L122-piper-v1.wav"),
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generated-dir", type=Path, required=True)
    parser.add_argument("--illustrative-audio-dir", type=Path, required=True)
    parser.add_argument("--illustrative-manifest", type=Path, required=True)
    parser.add_argument("--curriculum", type=Path,
                        default=Path("release-data/successor-preview/curriculum-5b58178b30f22809b3dd25846ab3d77c0308ad64f24a20c6e30bd0f7035cdcf7.json"))
    parser.add_argument("--site-root", type=Path, default=Path("learner-site"))
    parser.add_argument("--mapping-output", type=Path,
                        default=Path("release-data/successor-preview/piper-audio-overlay-v1.json"))
    args = parser.parse_args()
    generated = json.loads((args.generated_dir / "manifest.json").read_bytes())
    mapping_bytes = (args.generated_dir / "media-mapping.json").read_bytes()
    mapping = json.loads(mapping_bytes)
    if (generated.get("schema") != "skandisk_piper_word_audio_rollout_v1"
            or generated.get("counts", {}).get("rendered_words") != 1900
            or generated.get("counts", {}).get("unsupported_rows") != 0
            or generated.get("media_mapping_sha256") != sha(mapping_bytes)
            or mapping.get("schema") != "skandisk_piper_media_mapping_v1"):
        raise ValueError("scratch Piper batch receipt is invalid")
    root = args.site_root
    pronunciation_path = root / "data/pronunciation.json"
    pronunciation_bytes = pronunciation_path.read_bytes()
    pronunciation = json.loads(pronunciation_bytes)
    is_original_site_source = sha(pronunciation_bytes) == generated["inputs"].get("site_pronunciation_sha256")
    output_by_id = generated["outputs"]
    aliases = generated.get("site_aliases", [])
    if len(aliases) != 10:
        raise ValueError("expected ten active project pronunciation aliases")
    media_dir = root / "media"
    for alias in aliases:
        candidate_id, filename = alias["candidate_id"], alias["filename"]
        source = args.generated_dir / "site-media" / filename
        data = source.read_bytes()
        if len(data) != alias["bytes"] or sha(data) != alias["sha256"]:
            raise ValueError("site alias differs from its generated batch receipt")
        media_dir.mkdir(parents=True, exist_ok=True)
        (media_dir / filename).write_bytes(data)
        sample = next((row for row in pronunciation["examples"]
                       if row.get("candidate_id") == candidate_id and row.get("scope") == "project_candidate"), None)
        if sample is None or sample.get("ipa_proposal") is None:
            raise ValueError("site project pronunciation has no exact candidate/IPA binding")
        output = output_by_id.get(candidate_id)
        if output is None or sample["ipa_proposal"] != next(
                row["ipa_proposal"] for row in json.loads(
                    args.curriculum.read_bytes())["entries"]
                if row["candidate_id"] == candidate_id):
            raise ValueError("site project sample IPA differs from the exact 0.4 draft")
        if output["sha256"] != alias["sha256"]:
            raise ValueError("site alias digest differs from the candidate word rendering")
        sample["description"] = sample["description"].replace(
            "Synthetic proposal audio from the Swedish eSpeak NG sv voice;",
            "Synthetic proposal audio from Piper 1.8.0's Norwegian Talesyntese medium voice;")
        if "Piper 1.8.0's Norwegian Talesyntese medium voice" not in sample["description"]:
            raise ValueError("site project sample still names the previous speech engine")
    if not is_original_site_source and any(
            "Piper 1.8.0's Norwegian Talesyntese medium voice" not in sample["description"]
            for sample in pronunciation["examples"] if sample.get("scope") == "project_candidate"):
        raise ValueError("site pronunciation data differs from the original and assembled release")
    pronunciation_path.write_text(json.dumps(pronunciation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    source_manifest = json.loads(args.illustrative_manifest.read_bytes())
    lessons_path = root / "lessons-0.2.json"
    lessons_bytes = lessons_path.read_bytes()
    if (source_manifest.get("lesson_source_sha256") != LESSON_SOURCE_SHA256
            or sha(lessons_bytes) != LESSON_SOURCE_SHA256
            or source_manifest.get("schema") != "skandisk_illustrative_lesson_audio_v1"):
        raise ValueError("illustrative sentence audio is bound to a different lesson source")
    clip_rows = {(row.get("lesson_id"), row.get("example_text")): row
                 for row in source_manifest.get("clips", [])}
    if set(clip_rows) != set(LESSON_CLIPS):
        raise ValueError("illustrative sentence audio target set changed")
    public_clips = []
    index_path = root / "lesson-pronunciation-index.json"
    index = json.loads(index_path.read_bytes())
    for key, (source_name, output_name) in LESSON_CLIPS.items():
        source_clip = clip_rows[key]
        if source_clip.get("file") != source_name:
            raise ValueError("illustrative clip file identity changed")
        audio_bytes = (args.illustrative_audio_dir / source_name).read_bytes()
        if len(audio_bytes) != source_clip.get("bytes") or sha(audio_bytes) != source_clip.get("sha256"):
            raise ValueError("illustrative sentence WAV differs from source receipt")
        (media_dir / output_name).write_bytes(audio_bytes)
        audio_url = "./media/" + output_name
        public_clips.append({"lesson_id": key[0], "example_text": key[1], "file": output_name,
                             "audio_url": audio_url, "sha256": sha(audio_bytes), "bytes": len(audio_bytes)})
        row = next((item for item in index["examples"]
                    if (item["lesson_id"], item["example_text"]) == key), None)
        if row is None:
            row = {"lesson_id": key[0], "example_text": key[1], "words": [], "example_audio": None}
            index["examples"].append(row)
        row["example_audio"] = {"audio_url": audio_url, "sha256": sha(audio_bytes),
                                "status": "illustrative_synthetic_reading"}
    for row in index["examples"]:
        for word in row["words"]:
            output = output_by_id.get(word["candidate_id"])
            if output is None:
                raise ValueError("lesson word reference is outside the rendered pronunciation set")
            word["audio_sha256"] = output["sha256"]
    index["provenance"]["scope"] = "word-level and illustrative example synthetic audio"
    index["provenance"]["note"] = (
        "Word IPA and audio are unverified drafts. Four exact lesson examples have illustrative synthetic Norwegian-voice readings; "
        "their names and prosody follow the voice and the possessive pronunciation of har is provisional. "
        "No sentence IPA or verified sentence pronunciation is supplied.")
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    public_manifest = {
        "schema": "skandisk_illustrative_lesson_audio_v1",
        "scope": "illustrative synthetic lesson readings only",
        "lesson_source_sha256": LESSON_SOURCE_SHA256,
        "engine": source_manifest["engine"],
        "engine_version": source_manifest["engine_version"],
        "voice": source_manifest["voice"],
        "model_revision": source_manifest["model_revision"],
        "model_sha256": source_manifest["model_sha256"],
        "config_sha256": source_manifest["config_sha256"],
        "model_card": source_manifest["model_card"],
        "evidence": "Illustrative synthetic readings. Names and prosody follow the Norwegian voice; possessive har is provisional. These clips are not verified sentence pronunciations.",
        "clips": public_clips,
    }
    (root / "lesson-audio-manifest.json").write_text(
        json.dumps(public_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    catalog_path = root / "locales/catalog.json"
    catalog = json.loads(catalog_path.read_bytes())
    localized = {
        "audioIllustrative": {
            "en": "Illustrative synthetic reading · Norwegian voice",
            "sv": "Illustrativ syntetisk uppläsning · norsk röst",
            "da": "Illustrativ syntetisk oplæsning · norsk stemme",
            "nb": "Illustrerende syntetisk opplesning · norsk stemme",
            "project": "Illustrative synthetic reading · Norwegian voice",
        },
        "audioCaveat": {
            "en": "Names and prosody follow the synthetic Norwegian voice; possessive har is provisional.",
            "sv": "Namnen och prosodin följer den syntetiska norska rösten; possessivt har är preliminärt.",
            "da": "Navnene og prosodien følger den syntetiske norske stemme; possessivt har er foreløbigt.",
            "nb": "Navn og prosodi følger den syntetiske norske stemmen; possessivt har er foreløpig.",
            "project": "Names and prosody follow the synthetic Norwegian voice; possessive har is provisional.",
        },
        "audioUnsupported": {
            "en": "Audio playback is not available in this browser.",
            "sv": "Ljuduppspelning är inte tillgänglig i den här webbläsaren.",
            "da": "Lydafspilning er ikke tilgængelig i denne browser.",
            "nb": "Lydavspilling er ikke tilgjengelig i denne nettleseren.",
            "project": "Audio playback is not available in this browser.",
        },
    }
    source_locale = catalog.get("source_locale", "en")
    for suffix, translations in localized.items():
        source_text = translations[source_locale]
        digest = sha(source_text.encode("utf-8"))
        for locale, text in translations.items():
            catalog["locales"][locale]["messages"]["learner.lesson." + suffix] = {
                "evidence_class": "model_proposed",
                "source_sha256": digest,
                "status": "source" if locale == source_locale else "draft",
                "text": text,
            }
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    mapping_output = args.mapping_output
    mapping_output.parent.mkdir(parents=True, exist_ok=True)
    mapping_output.write_bytes(mapping_bytes)
    package_dir = root / "downloads/successor"
    package_dir.mkdir(parents=True, exist_ok=True)
    for name in ("successor-fresh.apkg", "successor-upgrade.apkg",
                 "successor-upgrade-prior-preview.apkg", "successor.tsv"):
        shutil.copyfile(args.generated_dir / "packages" / name, package_dir / name)
    print(json.dumps({"site_aliases": len(aliases), "illustrative_sentence_audio": len(public_clips),
                      "apkg_paths": 3, "tsv_updated": True, "versioned_mapping_entries": len(mapping["entries"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
