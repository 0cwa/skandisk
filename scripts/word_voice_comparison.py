"""Package the two voice comparisons for the exact successor IPA inventory."""
from hashlib import sha256
import json
from zipfile import BadZipFile, ZipFile

LANGUAGES = ("sv", "da")
INDEX = "data/word-voices.json"
MEDIA = "media/word-voices"


def normalize_ipa(ipa):
    # The two voice configs encode the voiced velar plosive as IPA script g.
    return ipa.replace("g", "ɡ")


def clip_filename(language, ipa):
    target_hash = sha256(normalize_ipa(ipa).encode("utf-8")).hexdigest()
    return f"{language}-{target_hash[:20]}.mp3"


def package_word_voices(directory, curriculum_bytes, reference_voices, output, *, verify):
    """Write or verify the public index and all referenced comparison clips."""
    source = (directory / "manifest.json").read_bytes()
    manifest = json.loads(source)
    if (manifest.get("schema") != "skandisk_word_voice_comparison_v1"
            or manifest.get("curriculum_sha256") != sha256(curriculum_bytes).hexdigest()
            or manifest.get("engine") != "Piper 1.8.0"
            or manifest["voices"] != {language: reference_voices[language] for language in LANGUAGES}):
        raise ValueError("word voice manifest must bind the exact curriculum and two Piper voices")

    targets = {
        row["candidate_id"]: row["ipa_proposal"]
        for row in json.loads(curriculum_bytes)["entries"]
        if row.get("audio_filename")
    }
    if len(targets) != 1900 or targets.keys() != manifest["entries"].keys():
        raise ValueError("word voice comparison must cover exactly the 1,900 audio-bearing entries")
    index = {}
    expected = {language: {} for language in LANGUAGES}
    for candidate, ipa in targets.items():
        comparisons = manifest["entries"][candidate]
        if set(comparisons) != set(LANGUAGES):
            raise ValueError(f"Incomplete word voice comparison for {candidate}")
        index[candidate] = {}
        for language, clip in comparisons.items():
            filename = clip_filename(language, ipa)
            if clip["file"] != filename:
                raise ValueError(f"Wrong word voice filename for {candidate}")
            previous = expected[language].setdefault(filename, clip)
            if previous != clip:
                raise ValueError(f"Inconsistent word voice receipt for {filename}")
            index[candidate][language] = f"./{MEDIA}/{filename}"

    media = output / MEDIA
    index_path = output / INDEX
    index_bytes = (json.dumps({"schema": "skandisk_word_voice_index_v1", "entries": index},
                              ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    if verify:
        if index_path.read_bytes() != index_bytes or {file.name for file in media.iterdir()} != {
                name for clips in expected.values() for name in clips}:
            raise ValueError("site word voice index or file closure differs from the comparison manifest")
    else:
        media.mkdir()
        with index_path.open("xb") as file:
            file.write(index_bytes)

    for language, clips in expected.items():
        try:
            with ZipFile(directory / f"{language}.zip") as archive:
                names = archive.namelist()
                if len(names) != len(clips) or set(names) != clips.keys():
                    raise ValueError(f"The {language} word voice archive has the wrong file inventory")
                for name, clip in clips.items():
                    member = archive.getinfo(name)
                    if not member.file_size or member.file_size != clip["bytes"]:
                        raise ValueError(f"Unexpected word voice clip size for {name}")
                    data = archive.read(member)
                    if sha256(data).hexdigest() != clip["sha256"]:
                        raise ValueError(f"Wrong word voice digest for {name}")
                    path = media / name
                    if verify:
                        if path.is_symlink() or path.read_bytes() != data:
                            raise ValueError(f"Published word voice differs for {name}")
                    else:
                        path.write_bytes(data)
        except BadZipFile as exc:
            raise ValueError(f"Invalid {language} word voice archive") from exc
    return {"manifest_sha256": sha256(source).hexdigest(), "entries": len(index),
            "clips": {key: len(value) for key, value in expected.items()}}
