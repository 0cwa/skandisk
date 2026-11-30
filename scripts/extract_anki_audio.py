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
import wave
from zipfile import BadZipFile, ZipFile


class AudioBuildError(ValueError):
    """The APKG media map does not exactly match the curriculum audio set."""


ANKI_MEMBER = re.compile(r"\d+$")
SAFE_WAV = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.wav", re.I)
MAX_MAP_BYTES = 1_000_000
MAX_WAV_BYTES = 8 * 1024 * 1024
MAX_TOTAL_WAV_BYTES = 512 * 1024 * 1024
MAX_MEDIA_FILES = 5_000
WAVE_READ_FRAMES = 16_384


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
        if filename == "":
            filename = None
        if url == "":
            url = None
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
        info = archive.getinfo("media")
        if info.file_size > MAX_MAP_BYTES:
            raise AudioBuildError("APKG media map exceeds its size limit")
        mapping = json.loads(archive.read(info), object_pairs_hook=_unique_object)
    except (KeyError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise AudioBuildError("APKG media map is missing or invalid") from exc
    if not isinstance(mapping, dict) or any(
            not isinstance(index, str) or not ANKI_MEMBER.fullmatch(index)
            or not isinstance(name, str) for index, name in mapping.items()):
        raise AudioBuildError("APKG media map must map numeric members to filenames")
    if len(set(mapping.values())) != len(mapping):
        raise AudioBuildError("APKG media map contains duplicate filenames")
    if len(mapping) > MAX_MEDIA_FILES:
        raise AudioBuildError("APKG media map exceeds its entry limit")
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


def _regular_media_member(archive: ZipFile, index: str):
    try:
        info = archive.getinfo(index)
    except KeyError as exc:
        raise AudioBuildError("APKG media map points to a missing archive member") from exc
    mode = info.external_attr >> 16
    if info.is_dir() or (stat.S_IFMT(mode) not in (0, stat.S_IFREG)):
        raise AudioBuildError("APKG media members must be regular files")
    if info.file_size > MAX_WAV_BYTES:
        raise AudioBuildError("referenced WAV exceeds its per-file size limit")
    return info


def _validate_wav(archive: ZipFile, info) -> None:
    try:
        with archive.open(info) as source, wave.open(source, "rb") as sample:
            channels = sample.getnchannels()
            sample_width = sample.getsampwidth()
            sample_rate = sample.getframerate()
            frames = sample.getnframes()
            if (channels < 1 or sample_width not in {1, 2, 3, 4, 8}
                    or sample_rate < 1 or frames < 1 or sample.getcomptype() != "NONE"):
                raise AudioBuildError("referenced APKG media is not a supported PCM WAV")
            expected_bytes = frames * channels * sample_width
            bytes_read = 0
            while bytes_read < expected_bytes:
                frame_count = min(WAVE_READ_FRAMES,
                                  (expected_bytes - bytes_read) // (channels * sample_width))
                block = sample.readframes(frame_count)
                if not block:
                    raise AudioBuildError("referenced WAV data is truncated")
                bytes_read += len(block)
            if bytes_read != expected_bytes:
                raise AudioBuildError("referenced WAV frame data is malformed")
    except (wave.Error, EOFError, OSError) as exc:
        raise AudioBuildError("referenced APKG media must be a complete WAV file") from exc


def _files_equal(left: Path, archive: ZipFile, info) -> bool:
    try:
        with left.open("rb") as existing, archive.open(info) as source:
            while True:
                before = existing.read(64 * 1024)
                after = source.read(64 * 1024)
                if before != after:
                    return False
                if not before:
                    return True
    except OSError:
        return False


def _write_member(archive: ZipFile, info, target: Path) -> None:
    with archive.open(info) as source, target.open("wb") as destination:
        while True:
            block = source.read(64 * 1024)
            if not block:
                break
            destination.write(block)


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
            members = {name: _regular_media_member(archive, index)
                       for index, name in mapping.items()}
            total_size = sum(info.file_size for info in members.values())
            if total_size > MAX_TOTAL_WAV_BYTES:
                raise AudioBuildError("APKG WAV set exceeds its total size limit")
            for info in members.values():
                _validate_wav(archive, info)
            if media_directory.exists() and not media_directory.is_dir():
                raise AudioBuildError("media destination must be a directory")
            for name, info in members.items():
                target = media_directory / name
                if target.is_symlink():
                    raise AudioBuildError("existing media destination cannot be a symlink")
                if target.exists() and not _files_equal(target, archive, info):
                    raise AudioBuildError("APKG audio would overwrite different baseline media")
            media_directory.mkdir(parents=True, exist_ok=True)
            written = 0
            for name, info in members.items():
                target = media_directory / name
                if not target.exists():
                    _write_member(archive, info, target)
                    written += 1
    except BadZipFile as exc:
        raise AudioBuildError("APKG is not a valid ZIP archive") from exc
    return {"referenced_wav_files": len(requested), "written_wav_files": written,
            "preserved_identical_files": len(members) - written,
            "audio_bytes": sum(info.file_size for info in members.values())}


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
