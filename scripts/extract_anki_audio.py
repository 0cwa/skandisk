#!/usr/bin/env python3
"""Extract only the WAV files named by a projected learner curriculum.

Call this before writing the site manifest. Validation completes before any
media file is written, and existing media files are never removed or replaced.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path, PurePosixPath
import re
import stat
import sys
from zipfile import BadZipFile, ZipFile


class AudioBuildError(ValueError):
    """The APKG media map does not exactly match the curriculum audio set."""


ANKI_MEMBER = re.compile(r"\d+$")
SAFE_WAV = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.wav", re.I)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise AudioBuildError("APKG media map contains duplicate member IDs")
        result[key] = value
    return result


def _safe_basename(value: object) -> str:
    if (not isinstance(value, str) or not SAFE_WAV.fullmatch(value)
            or value in {".", ".."} or PurePosixPath(value).name != value
            or "/" in value or "\\" in value):
        raise AudioBuildError("curriculum audio references must be safe WAV basenames")
    return value


def referenced_audio_names(curriculum: dict) -> set[str]:
    """Return the exact WAV names used by entries and reject ambiguous refs."""
    entries = curriculum.get("entries") if isinstance(curriculum, dict) else None
    if not isinstance(entries, list):
        raise AudioBuildError("curriculum must contain an entries list")
    names = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise AudioBuildError("curriculum entries must be objects")
        filename = entry.get("audio_filename")
        url = entry.get("audio_url")
        url_name = None
        if url is not None:
            if not isinstance(url, str) or not url.startswith("./media/"):
                raise AudioBuildError("curriculum audio URLs must use ./media/<name>")
            url_name = _safe_basename(url.removeprefix("./media/"))
        filename = _safe_basename(filename) if filename is not None else None
        if filename and url_name and filename != url_name:
            raise AudioBuildError("audio_filename and audio_url identify different files")
        if filename or url_name:
            name = filename or url_name
            if name in names:
                raise AudioBuildError("a WAV filename is referenced by more than one curriculum entry")
            names.add(name)
    return names


def _read_media_map(archive: ZipFile) -> dict[str, str]:
    try:
        mapping = json.loads(archive.read("media"), object_pairs_hook=_unique_object)
    except (KeyError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise AudioBuildError("APKG media map is missing or invalid") from exc
    if not isinstance(mapping, dict) or any(
            not isinstance(index, str) or not ANKI_MEMBER.fullmatch(index)
            or not isinstance(name, str) for index, name in mapping.items()):
        raise AudioBuildError("APKG media map must map numeric members to filenames")
    if len(set(mapping.values())) != len(mapping):
        raise AudioBuildError("APKG media map contains duplicate filenames")
    name_counts = Counter(info.filename for info in archive.infolist())
    if any(name_counts[index] != 1 for index in mapping):
        raise AudioBuildError("APKG archive contains duplicate mapped media members")
    return mapping


def anki_media_filenames(apkg_path: Path) -> set[str]:
    """Return safe media basenames for projection before curriculum output.

    This allows a caller to give the projector the APKG's available asset
    names, then call ``extract_anki_audio`` on that projected curriculum.
    Exact curriculum/package closure is enforced by the extraction call.
    """
    try:
        with ZipFile(apkg_path) as archive:
            mapping = _read_media_map(archive)
            for name in mapping.values():
                _safe_basename(name)
            name_counts = Counter(info.filename for info in archive.infolist())
            if any(name_counts[index] != 1 for index in mapping):
                raise AudioBuildError("APKG archive contains duplicate mapped media members")
            return set(mapping.values())
    except BadZipFile as exc:
        raise AudioBuildError("APKG is not a valid ZIP archive") from exc


def _regular_media_member(archive: ZipFile, index: str) -> bytes:
    try:
        info = archive.getinfo(index)
    except KeyError as exc:
        raise AudioBuildError("APKG media map points to a missing archive member") from exc
    mode = info.external_attr >> 16
    if info.is_dir() or (stat.S_IFMT(mode) not in (0, stat.S_IFREG)):
        raise AudioBuildError("APKG media members must be regular files")
    data = archive.read(info)
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise AudioBuildError("referenced APKG media must contain WAV data")
    return data


def extract_anki_audio(apkg_path: Path, curriculum_path: Path, media_directory: Path) -> dict:
    """Validate exact APKG/curriculum closure, then add WAV files to the site.

    The APKG must contain exactly the WAV names referenced by the curriculum.
    Existing site media is preserved; an existing same-name file must be
    byte-identical. Callers should generate the site manifest only after this
    function returns successfully.
    """
    try:
        curriculum = json.loads(curriculum_path.read_bytes())
    except (OSError, json.JSONDecodeError) as exc:
        raise AudioBuildError("curriculum file is missing or invalid") from exc
    requested = referenced_audio_names(curriculum)
    try:
        with ZipFile(apkg_path) as archive:
            mapping = _read_media_map(archive)
            mapped_names = set(mapping.values())
            for name in mapped_names:
                _safe_basename(name)
            missing = requested - mapped_names
            extra = mapped_names - requested
            if missing:
                raise AudioBuildError("APKG is missing curriculum-referenced audio files")
            if extra:
                raise AudioBuildError("APKG contains media outside the curriculum audio set")
            payloads = {name: _regular_media_member(archive, index)
                        for index, name in mapping.items()}
    except BadZipFile as exc:
        raise AudioBuildError("APKG is not a valid ZIP archive") from exc

    if media_directory.exists() and not media_directory.is_dir():
        raise AudioBuildError("media destination must be a directory")
    for name, data in payloads.items():
        target = media_directory / name
        if target.is_symlink():
            raise AudioBuildError("existing media destination cannot be a symlink")
        if target.exists() and target.read_bytes() != data:
            raise AudioBuildError("APKG audio would overwrite different baseline media")

    media_directory.mkdir(parents=True, exist_ok=True)
    written = 0
    for name, data in payloads.items():
        target = media_directory / name
        if not target.exists():
            target.write_bytes(data)
            written += 1
    return {"referenced_wav_files": len(requested), "written_wav_files": written,
            "preserved_identical_files": len(payloads) - written}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apkg", type=Path, required=True)
    parser.add_argument("--curriculum", type=Path, required=True)
    parser.add_argument("--media-directory", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = extract_anki_audio(args.apkg, args.curriculum, args.media_directory)
    except (AudioBuildError, OSError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2
    print(json.dumps({"verified": True, **result}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
