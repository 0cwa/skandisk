"""Render all authored Skandisk examples as illustrative three-voice readings."""
import argparse
from importlib.metadata import version
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile, ZipInfo

from expand_piper_readings import VOICES, load_voice, render
from phrase_voice_comparison import LANGUAGES, SEPARATORS, clip_name, digest, targets
from render_word_voice_comparisons import encode_mp3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lessons", type=Path, required=True)
    parser.add_argument("--curriculum", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    for language in LANGUAGES:
        parser.add_argument(f"--{language}-model", type=Path, required=True)
    args = parser.parse_args()
    if (version("piper-tts"), version("onnxruntime")) != ("1.8.0", "1.32.0"):
        raise ValueError("Use the pinned Piper pronunciation runtime")
    lessons, curriculum = args.lessons.read_bytes(), args.curriculum.read_bytes()
    entries = {text: {} for text in targets(lessons, curriculum)}
    args.output.mkdir()
    with ZipFile(args.output / "clips.zip", "x") as archive:
        for language in LANGUAGES:
            voice = load_voice(getattr(args, f"{language}_model"), language)
            for text, clips in entries.items():
                prompt = " ".join(SEPARATORS.split(text))
                audio = encode_mp3(render(voice, prompt))
                filename = clip_name(language, text)
                archive.writestr(ZipInfo(filename), audio)
                clips[language] = {"file": filename, "sha256": digest(audio), "bytes": len(audio)}
            print(f"{language}: {len(entries)} phrases", flush=True)
    manifest = {"schema": "skandisk_phrase_voice_comparison_v1", "lesson_sha256": digest(lessons),
                "curriculum_sha256": digest(curriculum), "voices": {name: VOICES[name] for name in LANGUAGES},
                "engine": "Piper 1.8.0", "entries": entries,
                "encoder": subprocess.check_output(["ffmpeg", "-version"], text=True).splitlines()[0]}
    (args.output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                                encoding="utf-8")


if __name__ == "__main__":
    main()
