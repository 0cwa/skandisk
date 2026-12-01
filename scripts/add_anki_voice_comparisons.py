"""Add optional word and illustrative example playback to existing Anki notes."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile, ZipInfo

AUDIO_FIELD = 11
PREVIOUS_REVISION = 1792540810
REVISION = PREVIOUS_REVISION + 1
LABELS = {"sv": "Swedish", "da": "Danish", "no": "Norwegian Bokmål"}
SOUND = re.compile(r"\[sound:([\w.-]+\.wav)\]")


def library(release, curriculum):
    words = json.loads((release / "word-voices/manifest.json").read_bytes())
    phrases = json.loads((release / "phrase-voices/manifest.json").read_bytes())
    if any(manifest["curriculum_sha256"] != sha256(curriculum).hexdigest() for manifest in (words, phrases)):
        raise ValueError("Voice assets are bound to a different curriculum")
    examples = {row["candidate_id"]: row["example"] for row in json.loads(curriculum)["entries"]
                if row.get("example") and row.get("example_evidence_class") == "model_proposed"}
    word_rows = words["entries"]
    example_rows = {candidate: phrases["entries"][text] for candidate, text in examples.items()}
    return word_rows, examples, example_rows


def additional_clips(words, phrases):
    """Map the exact expected Anki media names to their archive and digest."""
    media = {}
    for rows, is_phrase in ((words, False), (phrases, True)):
        for voices in rows.values():
            for language, clip in voices.items():
                name = ("phrase-" if is_phrase else "") + clip["file"]
                source = "phrase-voices/clips.zip" if is_phrase else f"word-voices/{language}.zip"
                media[name] = (source, clip["file"], clip["sha256"])
    return media


def players(voices, *, prefix=""):
    return "".join(
        f'<div>{LABELS[lang]} <audio controls preload="none" src="{escape(prefix + clip["file"], quote=True)}"></audio></div>'
        for lang, clip in voices.items()
    )


def updated_audio(candidate, previous, words, examples, phrases):
    comparison = ""
    if candidate in words:
        if not SOUND.fullmatch(previous):
            raise ValueError(f"Expected the original Norwegian sound on {candidate}")
        comparison = '<details><summary>Compare Swedish and Danish voices</summary>' + players(words[candidate]) + '</details>'
    if candidate in phrases:
        comparison += ('<details><summary>Illustrative synthetic example</summary><p>'
                       + escape(examples[candidate]) + '</p>' + players(phrases[candidate], prefix="phrase-") + '</details>')
    return previous + comparison


def patch_package(source, destination, release, words, examples, phrases):
    with ZipFile(source) as archive, ExitStack() as stack:
        original = json.loads(archive.read("media"))
        original_info = archive.infolist()
        if (len(original) != 1900 or len(set(original.values())) != len(original)
                or len({info.filename for info in original_info}) != len(original_info)):
            raise ValueError(f"Unexpected source media closure in {source}")
        connection = sqlite3.connect(":memory:")
        stack.callback(connection.close)
        previous_db = archive.read("collection.anki2")
        connection.deserialize(previous_db)
        notes = connection.execute("SELECT id, mod, flds FROM notes").fetchall()
        changes = {}
        included_examples, found_words = {}, set()
        for note_id, mod, text in notes:
            fields = text.split("\x1f")
            candidate = fields[0]
            updated = updated_audio(candidate, fields[AUDIO_FIELD], words, examples, phrases)
            if updated == fields[AUDIO_FIELD]:
                continue
            if mod != (PREVIOUS_REVISION if candidate in words else PREVIOUS_REVISION - 1):
                raise ValueError(f"Unexpected note revision for {candidate}")
            if candidate in words:
                found_words.add(candidate)
            if candidate in phrases:
                included_examples[candidate] = phrases[candidate]
            fields[AUDIO_FIELD] = updated
            changes[note_id] = "\x1f".join(fields)
        if found_words != words.keys():
            raise ValueError("Package did not cover every audio-bearing word")
        connection.executemany("UPDATE notes SET mod=?, flds=? WHERE id=?",
                               ((REVISION, fields, note_id) for note_id, fields in changes.items()))
        connection.commit()
        db = connection.serialize()
        extras = additional_clips(words, included_examples)
        if set(original.values()) & extras.keys():
            raise ValueError("New Anki media names collide with the existing package")
        added = {str(idx): name for idx, name in enumerate(sorted(extras), len(original))}
        if added.keys() & original.keys():
            raise ValueError("New Anki media slots collide with the existing package")
        archives = {name: stack.enter_context(ZipFile(release / name))
                    for name in {clip[0] for clip in extras.values()}}
        with ZipFile(destination, "x") as output:
            for info in original_info:
                data = archive.read(info)
                if info.filename == "collection.anki2":
                    data = db
                if info.filename == "media":
                    data = json.dumps(original | added, separators=(",", ":")).encode()
                output.writestr(info, data)
            for idx, name in added.items():
                archive_name, filename, digest = extras[name]
                data = archives[archive_name].read(filename)
                if sha256(data).hexdigest() != digest:
                    raise ValueError(f"Anki voice clip digest mismatch for {name}")
                output.writestr(ZipInfo(idx), data)
    return {"updated_notes": len(changes), "additional_media": len(extras),
            "illustrative_examples": len(included_examples), "note_revision": REVISION}


def patch_tsv(source, destination, words, examples, phrases):
    with source.open(encoding="utf-8", newline="") as incoming, destination.open("x", encoding="utf-8", newline="") as out:
        for line in incoming:
            if line.startswith("#"):
                out.write(line)
                continue
            fields = line.split("\t")
            if len(fields) != 16:
                raise ValueError("Unexpected successor TSV field count")
            # The TSV prepends the stable Anki GUID to the note fields.
            candidate = fields[1][1:-1].replace('""', '"')
            if candidate in words or candidate in phrases:
                original = fields[AUDIO_FIELD + 1][1:-1].replace('""', '"')
                audio = updated_audio(candidate, original, words, examples, phrases)
                fields[AUDIO_FIELD + 1] = '"' + audio.replace('"', '""') + '"'
            out.write("\t".join(fields))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--curriculum", type=Path, required=True)
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    words, examples, phrases = library(args.release, args.curriculum.read_bytes())
    args.output.mkdir()
    for name in ("successor-fresh.apkg", "successor-upgrade.apkg", "successor-upgrade-prior-preview.apkg"):
        print(name, patch_package(args.packages / name, args.output / name, args.release, words, examples, phrases))
    patch_tsv(args.packages / "successor.tsv", args.output / "successor.tsv", words, examples, phrases)


if __name__ == "__main__":
    main()
