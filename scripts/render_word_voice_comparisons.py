"""Render matched Swedish and Danish clips for the pinned Skandisk IPA inventory."""
import argparse
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import json
import subprocess
from zipfile import ZipFile, ZipInfo

from expand_piper_readings import VOICES, load_voice, render
from build_piper_pronunciation import CURRICULUM_SHA256
from word_voice_comparison import clip_filename, normalize_ipa


def digest(data):
    return sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--curriculum", type=Path, required=True)
    parser.add_argument("--swedish-model", type=Path, required=True)
    parser.add_argument("--danish-model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (version("piper-tts"), version("onnxruntime")) != ("1.8.0", "1.32.0"):
        raise ValueError("Use the pinned Piper pronunciation runtime")
    curriculum = args.curriculum
    output = args.output
    output.mkdir()
    models = {"sv": args.swedish_model, "da": args.danish_model}
    data = curriculum.read_bytes()
    if digest(data) != CURRICULUM_SHA256:
        raise ValueError("Unexpected curriculum bytes")
    rows = [row for row in json.loads(data)["entries"] if row.get("audio_filename")]
    records = {row["candidate_id"]: {} for row in rows}
    if len(records) != len(rows) or len(rows) != 1900:
        raise ValueError("Expected 1,900 distinct audio-bearing entries")
    for language, model in models.items():
        voice = load_voice(model, language)
        cache = {}
        with ZipFile(output / f"{language}.zip", "x") as archive:
            for idx, row in enumerate(rows, 1):
                if row["pronunciation_status"] != "synthetic_approximation_unverified":
                    raise ValueError(f"Unexpected pronunciation status for {row['candidate_id']}")
                ipa = normalize_ipa(row["ipa_proposal"])
                if ipa not in cache:
                    prompt = f"[[ {ipa} ]]"
                    if "".join(sum(voice.phonemize(prompt), [])) != ipa:
                        raise ValueError(f"Phone sequence changed for {row['candidate_id']}")
                    wav = render(voice, prompt)
                    audio = subprocess.run(
                        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "wav", "-i", "pipe:0",
                         "-c:a", "libmp3lame", "-b:a", "40k", "-write_xing", "0", "-id3v2_version", "0",
                         "-f", "mp3", "pipe:1"],
                        input=wav, stdout=subprocess.PIPE, check=True,
                    ).stdout
                    if not audio:
                        raise ValueError(f"Empty encoding for {row['candidate_id']}")
                    filename = clip_filename(language, ipa)
                    archive.writestr(ZipInfo(filename), audio)
                    cache[ipa] = {"file": filename, "sha256": digest(audio), "bytes": len(audio)}
                records[row["candidate_id"]][language] = cache[ipa]
                if idx % 250 == 0 or idx == len(rows):
                    print(language, idx, "of", len(rows), flush=True)
        print(language, len(cache), "distinct clips;", (output / f"{language}.zip").stat().st_size, "bytes", flush=True)
    manifest = {
        "schema": "skandisk_word_voice_comparison_v1",
        "curriculum_sha256": CURRICULUM_SHA256,
        "engine": "Piper 1.8.0",
        "encoder": subprocess.check_output(["ffmpeg", "-version"], text=True).splitlines()[0],
        "voices": {language: VOICES[language] for language in models},
        "entries": records,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
