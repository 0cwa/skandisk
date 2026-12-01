"""Bind three illustrative Piper readings to each authored learner example."""
from hashlib import sha256
import json
import re
from zipfile import ZipFile, BadZipFile

LANGUAGES = ("sv", "da", "no")
INDEX = "data/phrase-voices.json"
MEDIA = "media/phrase-voices"
SEPARATORS = re.compile(r" (?:/|—|→|·) ")


def digest(data):
    return sha256(data).hexdigest()


def targets(lesson_data, curriculum_data):
    lesson_text = [example["form"] for lesson in json.loads(lesson_data)["lessons"]
                   for example in lesson["examples"] if not example.get("pattern")]
    dictionary_text = [entry["example"] for entry in json.loads(curriculum_data)["entries"] if entry.get("example") and entry.get("example_evidence_class") == "model_proposed"]
    return sorted(set(lesson_text + dictionary_text))


def clip_name(language, text):
    return f"{language}-{digest(text.encode())[:20]}.mp3"


def package_phrase_voices(directory, lessons, curriculum, reference_voices, output, *, verify):
    source = (directory / "manifest.json").read_bytes()
    manifest = json.loads(source)
    if (manifest["schema"] != "skandisk_phrase_voice_comparison_v1"
            or manifest["lesson_sha256"] != digest(lessons)
            or manifest["curriculum_sha256"] != digest(curriculum)
            or manifest["voices"] != {language: reference_voices[language] for language in LANGUAGES}
            or manifest["engine"] != "Piper 1.8.0"):
        raise ValueError("phrase voice inputs or model pins differ")
    texts = targets(lessons, curriculum)
    if set(texts) != manifest["entries"].keys():
        raise ValueError("phrase voice inventory differs from authored examples")
    expected, index = {}, {}
    for text in texts:
        voices = manifest["entries"][text]
        if set(voices) != set(LANGUAGES):
            raise ValueError(f"Missing phrase voice for {text!r}")
        index[text] = {}
        for voice, clip in voices.items():
            filename = clip_name(voice, text)
            if clip["file"] != filename or filename in expected:
                raise ValueError(f"Invalid phrase voice receipt for {text!r}")
            expected[filename] = clip
            index[text][voice] = f"./{MEDIA}/{filename}"
    index_path, media = output / INDEX, output / MEDIA
    index_bytes = (json.dumps({"schema": "skandisk_phrase_voice_index_v1", "entries": index},
                              ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    if verify:
        if index_path.read_bytes() != index_bytes or {path.name for path in media.iterdir()} != expected.keys():
            raise ValueError("site phrase voice index or media inventory differs")
    else:
        media.mkdir()
        with index_path.open("xb") as stream:
            stream.write(index_bytes)
    try:
        with ZipFile(directory / "clips.zip") as archive:
            names = archive.namelist()
            if len(names) != len(expected) or set(names) != expected.keys():
                raise ValueError("phrase voice archive has the wrong clip inventory")
            for name, clip in expected.items():
                size = archive.getinfo(name).file_size
                if not size or size != clip["bytes"]:
                    raise ValueError(f"wrong phrase voice size for {name}")
                data = archive.read(name)
                if digest(data) != clip["sha256"]:
                    raise ValueError(f"wrong phrase voice digest for {name}")
                path = media / name
                if verify:
                    if path.is_symlink() or path.read_bytes() != data:
                        raise ValueError(f"published phrase voice differs for {name}")
                else:
                    path.write_bytes(data)
    except BadZipFile as exc:
        raise ValueError("invalid phrase voice archive") from exc
    return {"manifest_sha256": digest(source), "phrases": len(texts), "clips": len(expected)}
