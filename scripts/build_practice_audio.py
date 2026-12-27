#!/usr/bin/env python3
"""Build standalone, single-utterance practice MP3s. No network or playback.

Check with python3 scripts/build_practice_audio.py --verify (stdlib only).
Regenerate with python3.12 scripts/build_practice_audio.py --model "$MODEL"
using scripts/piper-pronunciation-requirements.lock, the pinned Norwegian
voice with its adjacent config and MODEL_CARD, and FFmpeg 9.1 (libmp3lame).
The batch order and seed matter. Use the same CPU/runtime for byte comparison.
Run scripts/test_practice_audio.py for live course and silent decode checks.
"""
from __future__ import annotations

import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import subprocess

import build_v2_anki_and_audio as v2

OUTPUT = v2.SITE / "practice/audio"
DICTIONARY_SHA256 = "6135fcf6615d6f50becef2341757b727dd927eb4cccff38170096cca357e2433"
SEED = 20261226
VOICE = {
    "name": "Norwegian Talesyntese medium",
    "note": "One synthetic voice for all roles. Draft Skandisk IPA, sounds and sentence rhythm are unverified.",
    "attribution": "../../downloads/successor/SOURCE_ATTRIBUTION.md#synthetic-pronunciation-audio",
    "engine": "Piper 1.8.0 (GPL-3.0-or-later)",
    "engine_url": "https://pypi.org/project/piper-tts/1.8.0/",
    "runtime": "ONNX Runtime 1.32.0 CPU",
    "repository": v2.VOICE_REPOSITORY,
    "revision": v2.VOICE_REVISION,
    "card": f"{v2.VOICE_REPOSITORY}/blob/{v2.VOICE_REVISION}/no/no_NO/talesyntese/medium/MODEL_CARD",
    "terms": "Repository MIT. Card reports CC0 Talesyntese data and CC0 rdh base. No output license inferred.",
    "model_sha256": v2.MODEL_SHA256,
    "config_sha256": v2.CONFIG_SHA256,
    "card_sha256": v2.MODEL_CARD_SHA256,
    "seed": SEED,
    "volume": 0.85,
    "encoding": "FFmpeg 9.1 libmp3lame, 32 kb/s mono MP3, 22050 Hz",
}

# Each ID selects a sense, each slot its grammatical role. Require an exact
# IPA-bearing accepted head even where an inflection has the same spelling.
# Multiword heads such as i morgen have their own stress and stay intact.
LINES = {
    "hello": ("Hej og velkommen!", "c_f71c4608c3.base c_f7e885aeee.base c_86db8e5726.common"),
    "cafe": ("Te med melk, takk.", "c_42f65cdd62.sg_ind c_7ad68991fa.base c_038e19b50f.sg_ind c_ab3b798fed.base"),
    "note": ("Hjemme i morgen?", "c_bac27c8025.base c_6504782f8a.base"),
    "time": ("En time til?", "c_03968a1de5.common c_9b333fe90f.sg_ind c_d24d9f6186.base"),
    "ask": ("Når og hvor?", "c_02e66faa31.base c_f7e885aeee.base c_0048fe22ab.base"),
    "home": ("Ta med en bok!", "c_fa6926a71b.imperative c_03968a1de5.common c_c0d386cfa2.sg_ind"),
    "sound": ("Gå eller køre bil?", "c_92e6d37ea9.infinitive c_c417399e4b.base "
              "c_f727516668.infinitive c_c6708a7895.sg_ind"),
    "people": ("For mig eller for jer?", "c_2bf4bfa62c.base c_d832df10c1.object c_c417399e4b.base "
               "c_2bf4bfa62c.base c_2cd4337856.object"),
    "size": ("En stor bok?", "c_03968a1de5.common c_327b543e07.common c_c0d386cfa2.sg_ind"),
    "owner": ("Min bok eller din bok?", "c_87e12ff092.common c_c0d386cfa2.sg_ind c_c417399e4b.base "
              "c_9719f2c907.common c_c0d386cfa2.sg_ind"),
    "past": ("I går eller i dag?", "c_67e9d5280b.base c_c417399e4b.base c_127242c634.base"),
    "dare": ("Nej, ikke i dag.", "c_b2ac1ae9da.base c_1bc7fdfc19.base c_127242c634.base"),
    "compare": ("En god bok!", "c_03968a1de5.common c_fad7dd9e03.common c_c0d386cfa2.sg_ind"),
    "numbers": ("To eller nio?", "c_3fcd3fade3.base c_c417399e4b.base c_73f54c4ce3.base"),
    "town": ("I en by eller i en landsby?", "c_96f2ca5be2.base c_03968a1de5.common c_417e17843b.sg_ind "
             "c_c417399e4b.base c_96f2ca5be2.base c_03968a1de5.common c_d550cb30c2.sg_ind"),
    "morning": ("Morgenmad eller lunch?", "c_61bb5c5552.sg_ind c_c417399e4b.base c_225457fa10.sg_ind"),
    "vis": ("En vis kvinne.", "c_03968a1de5.common c_9944b29ddf.common c_2a555d9236.sg_ind"),
    "pass": ("Ge mig salt, takk.", "c_4f856844a5.imperative c_d832df10c1.object c_486711d2dd.sg_ind c_ab3b798fed.base"),
    "row": ("Stå i en rekke!", "c_ee95cc90f9.imperative c_96f2ca5be2.base c_03968a1de5.common c_438f443443.sg_ind"),
    "news": ("Åpne en avis!", "c_6c067bbc60.imperative c_03968a1de5.common c_bc1124e3d0.sg_ind"),
    "again": ("Nu igen?", "c_7f7e515a73.base c_42d75ab7ef.base"),
}
CAFE = [
    ("Kaffe eller te?", "c_e50b00c360.sg_ind c_c417399e4b.base c_42f65cdd62.sg_ind"),
    LINES["cafe"],
    ("Og du?", "c_f7e885aeee.base c_d9c26afeac.subject"),
    ("Kaffe, takk.", "c_e50b00c360.sg_ind c_ab3b798fed.base"),
]


def utterance(entries, text, roles):
    words, sounds = [], []
    rest = text.lower()
    for role in roles.split():
        cid, slot = role.split(".")
        entry = entries[cid]
        matches = [a for a in entry["af"] if a["f"] == a["sl"].get(slot) and a["ipa"]
                   and re.match(re.escape(a["f"]) + r"(?=[ ,.!?])", rest)]
        if len(matches) != 1:
            raise ValueError(f"{text!r}: no unique exact IPA for {role} at {rest!r}")
        form = matches[0]
        rest = rest[len(form["f"]):]
        punctuation = rest[0] if rest[0] in ",.!?" else ""
        rest = rest[len(punctuation):].removeprefix(" ")
        words.append({"id": cid, "form": form["f"], "slot": slot, "pos": entry["p"],
                      "meaning": entry["m"], "ipa": form["ipa"]})
        sounds.append(form["ipa"].replace(".", "") + punctuation)
    if rest or not text.endswith((".", "!", "?")):
        raise ValueError(f"Incomplete mapping for {text!r}")
    return {"text": text, "words": words, "prompt": f"[[ {' '.join(sounds)} ]]"}


def synthesize(model):
    # Import the pinned runtime only for regeneration.
    import onnxruntime
    from piper import PiperVoice
    from expand_piper_readings import render

    config = model.with_suffix(model.suffix + ".json")
    for path, digest in [(model, v2.MODEL_SHA256), (config, v2.CONFIG_SHA256),
                         (model.parent / "MODEL_CARD", v2.MODEL_CARD_SHA256)]:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"Unrecognized voice input: {path.name}")
    if (version("piper-tts") != "1.8.0" or onnxruntime.__version__ != "1.32.0"
            or subprocess.check_output(["ffmpeg", "-version"]).split()[2] != b"9.1"):
        raise ValueError("Use the locked Piper runtime and FFmpeg 9.1")
    onnxruntime.set_seed(SEED)
    voice = PiperVoice.load(model, config)

    def encode(prompt):
        raw = prompt.removeprefix("[[ ").removesuffix(" ]]")
        if voice.phonemize(prompt) != [list(raw)]:
            raise ValueError(f"Piper changed the raw IPA stream: {prompt}")
        # render checks the phoneme map, WAV format, silence and clipping.
        return v2.wav_to_mp3(render(voice, prompt))

    return encode


def build(encode=None):
    raw = v2.V2_DICT.read_bytes()
    if v2.sha256_bytes(raw) != DICTIONARY_SHA256:
        raise ValueError("Expected the reviewed site dictionary")
    dictionary = json.loads(raw)
    entries = {entry["id"]: entry for entry in dictionary["entries"]}
    files, recordings = {}, {}

    def record(name, line):
        if line not in recordings:
            info = utterance(entries, *line)
            filename = name + ".mp3"
            data = encode(info["prompt"]) if encode else (OUTPUT / filename).read_bytes()
            files[filename] = data
            recordings[line] = dict(info, file=filename, bytes=len(data), sha256=v2.sha256_bytes(data))
        return recordings[line]

    manifest = {
        "source_commit": dictionary["source_commit"],
        "dictionary": "../../data/v2-dictionary.json",
        "dictionary_sha256": DICTIONARY_SHA256,
        "dictionary_attribution": "../../downloads/SOURCE_ATTRIBUTION.md",
        "scenes": "../scenes.mjs",
        "scene_commit": "90bc7bbefc552f178fdbf8847983e4756d601c1e",
        "texts": ("Café turns follow the dialogue in order. The café clip repeats its build line. "
                  "Compare uses the first dialogue line. Other clips are original prompts on the scene theme."),
        "producer": "scripts/build_practice_audio.py",
        "voice": VOICE,
        "clips": {key: record(key, line) for key, line in LINES.items()},
        "cafeTurns": [record(f"cafe-{i}", line) for i, line in enumerate(CAFE, 1)],
    }
    files["manifest.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode()
    return files


def verify():
    expected = build()
    if {p.name for p in OUTPUT.iterdir()} != expected.keys():
        raise ValueError("Missing or unexpected practice audio files")
    if (OUTPUT / "manifest.json").read_bytes() != expected["manifest.json"]:
        raise ValueError("Practice audio manifest, word provenance or MP3 hashes differ")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--model", type=Path, help="Local Norwegian Talesyntese medium voice")
    args = parser.parse_args()
    if args.model:
        files = build(synthesize(args.model))
        OUTPUT.mkdir(exist_ok=True)
        for name, data in files.items():
            (OUTPUT / name).write_bytes(data)
    verify()
    print(f"Verified {len(LINES)} scenes and {len(CAFE)} café turns.")


if __name__ == "__main__":
    main()
