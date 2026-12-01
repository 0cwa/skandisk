#!/usr/bin/env python3
"""Render the 0.4 pronunciation proposals with the pinned Piper voice.

The input is the exact published IPA field, passed through Piper's raw-IPA
syntax. This script never asks Piper to derive pronunciation from spelling.
All output and the receipt are written to a caller-supplied scratch directory.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import re
import sqlite3
import wave
import zipfile

from piper import PiperVoice


CURRICULUM_SHA256 = "5b58178b30f22809b3dd25846ab3d77c0308ad64f24a20c6e30bd0f7035cdcf7"
VOICE_REPOSITORY = "https://huggingface.co/rhasspy/piper-voices"
VOICE_REVISION = "6b9cfaacb4fb2e02a9621227e3c1a48bec9710c3"
MODEL_SHA256 = "f5f33d4e2a67cbef7cc5bab6d4b773a815e6a5cb02438509ea9b7493696f539f"
CONFIG_SHA256 = "48a75caac2cd2515e85aa4bc3fbf6c2c5f3b663b811291ca0a71628a51b05865"
MODEL_CARD_SHA256 = "d728ecea4943d315ee7e4cd5de00f425a40b79c691e01f72062f4c9ebaaa8bb6"
EXPECTED_ROWS = 1900
PUBLISHED_NOTE_MOD = 1792540809
PRONUNCIATION_REFRESH_MOD = PUBLISHED_NOTE_MOD + 1
SAFE_WAV = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.wav\Z")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _db_snapshot(connection: sqlite3.Connection):
    schema = connection.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name"
    ).fetchall()
    tables = {}
    for kind, name, _, _ in schema:
        if kind != "table":
            continue
        escaped = '"' + name.replace('"', '""') + '"'
        cursor = connection.execute("SELECT * FROM " + escaped)
        rows = cursor.fetchall()
        key = lambda row: json.dumps(row, ensure_ascii=False, default=lambda value: value.hex()
                                     if isinstance(value, bytes) else str(value), separators=(",", ":"))
        tables[name] = {"columns": [item[0] for item in cursor.description],
                        "rows": sorted(rows, key=key)}
    return {"schema": schema, "tables": tables}


def patch_package(source: Path, destination: Path, audio: dict, media_dir: Path) -> dict:
    """Create a versioned-media refresh with a minimal canonical note revision.

    The ZIP database is kept logically identical except for the 1,900 audio
    links and their fixed mod timestamp. Card and review-history tables remain
    unchanged, as do note IDs, GUIDs, and all non-audio fields.
    """
    with zipfile.ZipFile(source) as archive:
        members = {info.filename: archive.read(info) for info in archive.infolist()}
        infos = {info.filename: info for info in archive.infolist()}
        if len(members) != len(infos) or "collection.anki2" not in members or "media" not in members:
            raise ValueError(f"unsupported APKG archive: {source}")
    media_map = json.loads(members["media"])
    if not isinstance(media_map, dict) or len(media_map) != EXPECTED_ROWS:
        raise ValueError(f"APKG media count is not {EXPECTED_ROWS}: {source}")
    names = list(media_map.values())
    if set(names) != {row["replaces_filename"] for row in audio.values()}:
        raise ValueError(f"APKG media closure differs from the 0.4 source audio: {source}")
    if any(index not in members for index in media_map):
        raise ValueError(f"APKG media map references a missing member: {source}")

    connection = sqlite3.connect(":memory:")
    connection.deserialize(members["collection.anki2"])
    if connection.execute("PRAGMA integrity_check").fetchone() != ("ok",):
        connection.close()
        raise ValueError(f"invalid collection database: {source}")
    before = _db_snapshot(connection)
    note_table = before["tables"].get("notes")
    if note_table is None:
        connection.close()
        raise ValueError(f"APKG has no notes table: {source}")
    columns = note_table["columns"]
    flds_index, sfld_index, mod_index = (columns.index(name) for name in ("flds", "sfld", "mod"))
    expected_rows = {row[0]: list(row) for row in note_table["rows"]}
    ref_pattern = re.compile(r"\[sound:([^\]]+)\]")
    updated = 0
    for note_id, old in expected_rows.items():
        fields = old[flds_index].split("\x1f")
        candidate_id = fields[0] if fields else ""
        if candidate_id not in audio:
            continue
        if old[mod_index] != PUBLISHED_NOTE_MOD:
            raise ValueError(f"unexpected source note mod for {candidate_id}: {old[mod_index]}")
        mapping = audio[candidate_id]
        old_ref = f"[sound:{mapping['replaces_filename']}]"
        new_ref = f"[sound:{mapping['filename']}]"
        matches = sum(field.count(old_ref) for field in fields)
        if matches != 1:
            raise ValueError(f"expected one audio link for {candidate_id}, got {matches}")
        changed_fields = [field.replace(old_ref, new_ref) for field in fields]
        if sum(field != prior for field, prior in zip(changed_fields, fields)) != 1:
            raise ValueError(f"audio link is not confined to one field for {candidate_id}")
        connection.execute("UPDATE notes SET flds=?, mod=? WHERE id=?",
                           ("\x1f".join(changed_fields), PRONUNCIATION_REFRESH_MOD, note_id))
        old[flds_index] = "\x1f".join(changed_fields)
        old[mod_index] = PRONUNCIATION_REFRESH_MOD
        updated += 1
    if updated != EXPECTED_ROWS or len(audio) != EXPECTED_ROWS:
        connection.close()
        raise ValueError(f"updated {updated} audio notes; expected {EXPECTED_ROWS}")
    after = _db_snapshot(connection)
    expected = {"schema": before["schema"], "tables": {
        name: {"columns": table["columns"],
               "rows": sorted((tuple(expected_rows[row[0]]) if name == "notes" else row
                               for row in table["rows"]),
                              key=lambda row: json.dumps(row, ensure_ascii=False,
                                  default=lambda value: value.hex() if isinstance(value, bytes) else str(value),
                                  separators=(",", ":")))}
        for name, table in before["tables"].items()
    }}
    if after != expected:
        connection.close()
        raise ValueError("APKG changes escaped the canonical Pronunciation field and note mod")
    connection.commit()
    members["collection.anki2"] = connection.serialize()
    connection.close()

    new_media_map = {}
    for index, old_filename in media_map.items():
        new_filename = next(row["filename"] for row in audio.values()
                            if row["replaces_filename"] == old_filename)
        new_media_map[index] = new_filename
        members[index] = (media_dir / new_filename).read_bytes()
    members["media"] = json.dumps(new_media_map, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w") as archive:
        for name, data in members.items():
            source_info = infos[name]
            archive.writestr(source_info, data, compress_type=source_info.compress_type)
    with zipfile.ZipFile(destination) as archive:
        if hashlib.sha256(archive.read("collection.anki2")).hexdigest() != sha(members["collection.anki2"]):
            raise ValueError("APKG database bytes changed during archive writing")
        output_map = json.loads(archive.read("media"))
        expected_names = {row["filename"] for row in audio.values()}
        if len(output_map) != EXPECTED_ROWS or set(output_map.values()) != expected_names:
            raise ValueError("refreshed APKG media map is not the exact versioned audio set")
        output_connection = sqlite3.connect(":memory:")
        output_connection.deserialize(archive.read("collection.anki2"))
        if output_connection.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            output_connection.close()
            raise ValueError("refreshed APKG database failed integrity_check")
        audio_refs = set()
        for (fields,) in output_connection.execute("SELECT flds FROM notes"):
            audio_refs.update(re.findall(r"\[sound:([^\]]+)\]", fields))
        output_connection.close()
        if audio_refs != expected_names:
            raise ValueError("refreshed APKG Audio references do not close over versioned media")
    return {"source": source.name, "output": destination.name, "updated_notes": updated,
            "note_mod": PRONUNCIATION_REFRESH_MOD, "media_files": len(new_media_map),
            "source_sha256": sha(source.read_bytes()), "output_sha256": sha(destination.read_bytes()),
            "source_db_sha256": sha(zipfile.ZipFile(source).read("collection.anki2")),
            "output_db_sha256": sha(members["collection.anki2"]),
            "output_bytes": destination.stat().st_size}


def patch_tsv(source: Path, destination: Path, audio: dict) -> dict:
    data = source.read_bytes()
    if not data.startswith(b"#separator:tab\n"):
        raise ValueError("successor TSV header changed")
    text = data.decode("utf-8")
    replacements = 0
    for row in audio.values():
        old = f"[sound:{row['replaces_filename']}]"
        new = f"[sound:{row['filename']}]"
        count = text.count(old)
        if count != 1:
            raise ValueError(f"expected one TSV reference to {row['replaces_filename']}, got {count}")
        text = text.replace(old, new)
        replacements += count
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text, encoding="utf-8", newline="")
    return {"source": source.name, "output": destination.name, "audio_links_updated": replacements,
            "bytes": destination.stat().st_size}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--curriculum", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--site-pronunciation", type=Path,
                        help="also render active project_candidate aliases from this file")
    parser.add_argument("--package", action="append", type=Path, default=[],
                        help="current successor APKG to refresh; may be supplied three times")
    parser.add_argument("--tsv", type=Path, help="paired current successor TSV to refresh")
    args = parser.parse_args()

    curriculum_bytes = args.curriculum.read_bytes()
    model_bytes = args.model.read_bytes()
    config_bytes = args.config.read_bytes()
    model_card_path = args.model.parent / "MODEL_CARD"
    model_card_bytes = model_card_path.read_bytes()
    curriculum_sha = sha(curriculum_bytes)
    if curriculum_sha != CURRICULUM_SHA256:
        raise ValueError(f"unexpected 0.4 curriculum hash: {curriculum_sha}")
    if sha(model_bytes) != MODEL_SHA256 or sha(config_bytes) != CONFIG_SHA256:
        raise ValueError("pinned Talesyntese model/config hash mismatch")
    if sha(model_card_bytes) != MODEL_CARD_SHA256:
        raise ValueError("pinned Talesyntese model-card hash mismatch")

    curriculum = json.loads(curriculum_bytes)
    entries = curriculum.get("entries")
    if not isinstance(entries, list):
        raise ValueError("curriculum has no entry list")
    rows = [row for row in entries if row.get("audio_filename")]
    if len(rows) != EXPECTED_ROWS:
        raise ValueError(f"expected {EXPECTED_ROWS} audio-linked entries, got {len(rows)}")
    if len({row["candidate_id"] for row in rows}) != len(rows):
        raise ValueError("duplicate candidate IDs in audio-linked entries")

    out_root = args.output_dir
    media_dir = out_root / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    import onnxruntime

    onnxruntime.set_seed(20261201)
    voice = PiperVoice.load(args.model, args.config)
    phoneme_audit = []
    rendered = {}
    unsupported = {}
    prior_manifest_path = out_root / "manifest.json"
    prior_manifest = load_json(prior_manifest_path) if prior_manifest_path.is_file() else {}
    prior_outputs = prior_manifest.get("outputs", {})
    for row in sorted(rows, key=lambda item: item["candidate_id"]):
        candidate_id = row.get("candidate_id")
        form = row.get("form")
        ipa = row.get("ipa_proposal")
        filename = row.get("audio_filename")
        if (row.get("pronunciation_status") != "synthetic_approximation_unverified"
                or not isinstance(ipa, str) or not ipa.strip()):
            unsupported.setdefault("missing_or_unapproved_display_IPA", []).append(candidate_id)
            continue
        if (not isinstance(candidate_id, str) or not candidate_id or not isinstance(form, str)
                or not SAFE_WAV.fullmatch(filename)
                or row.get("audio_url") != f"./media/{filename}"):
            unsupported.setdefault("unsafe_or_inconsistent_identity_path", []).append(candidate_id)
            continue
        prompt = f"[[ {ipa} ]]"
        try:
            groups = voice.phonemize(prompt)
            symbols = sorted({symbol for group in groups for symbol in group})
            missing = sorted(symbol for symbol in symbols if symbol not in voice.config.phoneme_id_map)
        except Exception as exc:  # retain exact row-level failure in the receipt
            unsupported.setdefault("phonemization_error", []).append(
                {"candidate_id": candidate_id, "error": f"{type(exc).__name__}: {exc}"})
            continue
        if missing:
            unsupported.setdefault("unmapped_model_phoneme", []).append(
                {"candidate_id": candidate_id, "symbols": missing})
            continue
        model_ids = [voice.phonemes_to_ids(group) for group in groups]
        versioned_filename = filename[:-4] + "-piper-v1.wav"
        destination = media_dir / versioned_filename
        previous = prior_outputs.get(candidate_id, {})
        original_destination = media_dir / filename
        destination_digest = sha(destination.read_bytes()) if destination.is_file() else None
        reusable = (destination_digest is not None
                    and previous.get("filename") == versioned_filename
                    and destination_digest == previous.get("sha256"))
        if not reusable:
            reusable = (destination_digest is not None and original_destination.is_file()
                        and previous.get("filename") == filename
                        and previous.get("sha256") == sha(original_destination.read_bytes())
                        and destination_digest == previous.get("sha256"))
        if not reusable:
            with wave.open(str(destination), "wb") as output:
                voice.synthesize_wav(prompt, output)
        with wave.open(str(destination), "rb") as result:
            params = result.getparams()
            frames = result.readframes(params.nframes)
        if params.framerate != 22050 or params.nchannels != 1 or params.sampwidth != 2 or not frames:
            raise ValueError(f"unsupported generated WAV format for {candidate_id}")
        data = destination.read_bytes()
        rendered[candidate_id] = {"filename": versioned_filename, "replaces_filename": filename,
                                  "sha256": sha(data), "bytes": len(data)}
        phoneme_audit.append({
            "candidate_id": candidate_id,
            "form": form,
            "ipa_proposal": ipa,
            "piper_input": prompt,
            "phoneme_groups": groups,
            "model_ids_by_sentence": model_ids,
            "unmapped_symbols": [],
        })
    if unsupported:
        (out_root / "unsupported.json").write_text(
            json.dumps(unsupported, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if len(rendered) != EXPECTED_ROWS or unsupported:
        categories = {name: len(rows) for name, rows in unsupported.items()}
        raise ValueError(f"rendered {len(rendered)}/{EXPECTED_ROWS}; unsupported categories/rows: {categories}")

    site_aliases = []
    if args.site_pronunciation:
        site = load_json(args.site_pronunciation)
        by_id = {row["candidate_id"]: row for row in entries}
        for sample in site.get("examples", []):
            if sample.get("scope") != "project_candidate":
                continue
            row = by_id.get(sample.get("candidate_id"))
            if (row is None or row.get("form") != sample.get("form")
                    or row.get("ipa_proposal") != sample.get("ipa_proposal")):
                raise ValueError("site project sample does not match exact 0.4 candidate and IPA")
            target = rendered.get(row["candidate_id"])
            if target is None:
                raise ValueError("site project sample has no 0.4 audio-linked render")
            alias = Path(sample.get("audio_url", "")).name
            if not SAFE_WAV.fullmatch(alias):
                raise ValueError("unsafe site project sample audio path")
            data = (media_dir / target["filename"]).read_bytes()
            (out_root / "site-media").mkdir(exist_ok=True)
            (out_root / "site-media" / alias).write_bytes(data)
            site_aliases.append({"candidate_id": row["candidate_id"], "filename": alias,
                                 "sha256": sha(data), "bytes": len(data)})
        if len(site_aliases) != 10:
            raise ValueError(f"expected ten active site project samples, got {len(site_aliases)}")

    packages = []
    if args.package:
        package_dir = out_root / "packages"
        for source in args.package:
            packages.append(patch_package(source, package_dir / source.name, rendered, media_dir))
        if len(packages) != 3:
            raise ValueError(f"expected three current APKG paths, got {len(packages)}")
    tsv_receipt = None
    if args.tsv:
        tsv_receipt = patch_tsv(args.tsv, out_root / "packages" / args.tsv.name, rendered)

    media_mapping = {
        "schema": "skandisk_piper_media_mapping_v1",
        "curriculum_sha256": curriculum_sha,
        "entries": [
            {"candidate_id": candidate_id,
             "source_filename": row["replaces_filename"],
             "package_filename": row["filename"],
             "sha256": row["sha256"]}
            for candidate_id, row in sorted(rendered.items())
        ],
    }
    media_mapping_bytes = (json.dumps(media_mapping, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    (out_root / "media-mapping.json").write_bytes(media_mapping_bytes)

    manifest = {
        "schema": "skandisk_piper_word_audio_rollout_v1",
        "scope": "word-level synthetic draft audio only; not a native recording or pronunciation validation",
        "inputs": {
            "curriculum_sha256": curriculum_sha,
            "model_repository": VOICE_REPOSITORY,
            "model_revision": VOICE_REVISION,
            "model_file": args.model.name,
            "model_sha256": sha(model_bytes),
            "config_file": args.config.name,
            "config_sha256": sha(config_bytes),
            "model_card_sha256": sha(model_card_bytes),
            "site_pronunciation_sha256": sha(args.site_pronunciation.read_bytes()) if args.site_pronunciation else None,
        },
        "runtime": {
            "python": platform.python_version(),
            "piper_tts": importlib.metadata.version("piper-tts"),
            "onnxruntime": importlib.metadata.version("onnxruntime"),
            "onnxruntime_seed": 20261201,
            "input_mode": "Piper raw eSpeak IPA block; spelling text path is never used",
            "inference_defaults": {"noise_scale": 0.5, "length_scale": 1.0, "noise_w_scale": 0.333},
        },
        "counts": {
            "curriculum_rows": len(entries), "rendered_words": len(rendered),
            "input_categories": {
                f"{status}|ipa={'yes' if has_ipa else 'no'}|audio={'yes' if has_audio else 'no'}": count
                for (status, has_ipa, has_audio), count in sorted(Counter(
                    (row.get("pronunciation_status", ""), bool(row.get("ipa_proposal")),
                     bool(row.get("audio_filename"))) for row in entries).items())
            },
            "unsupported_categories": 0, "unsupported_rows": 0,
            "site_project_samples": len(site_aliases),
        },
        "unsupported": unsupported,
        "outputs": rendered,
        "site_aliases": site_aliases,
        "media_mapping_sha256": sha(media_mapping_bytes),
        "packages": packages,
        "tsv": tsv_receipt,
        "notes": [
            "The IPA proposals remain machine-proposed and unverified.",
            "The WAVs are Piper synthesis from those proposals; the audio does not establish IPA correctness or faithful realization.",
            "The voice model's published training-data license is not a license determination for generated WAVs or this project's distribution.",
        ],
    }
    (out_root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (out_root / "phoneme-audit.json").write_text(
        json.dumps(phoneme_audit, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rendered_words": len(rendered), "site_project_samples": len(site_aliases),
                      "media_bytes": sum(item["bytes"] for item in rendered.values()),
                      "unsupported_categories": 0, "unsupported_rows": 0}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
