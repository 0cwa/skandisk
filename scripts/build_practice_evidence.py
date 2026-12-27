#!/usr/bin/env python3
"""Build the supplemental practice feed from the two checked-in v2 dictionaries.

Run python3 scripts/build_practice_evidence.py to regenerate, or add --verify
to compare bytes without writing. Counts are concepts with at least one usable
prompt, not counts of forms, measured proficiency or evidence for audio tasks.

read holds Skandisk heads that can prompt a meaning. write holds source cues
that can prompt a Skandisk head. Neither is an exhaustive answer key. Use the
site entry for accepted target forms and the complete English gloss. native
records direct witnesses even when a prompt needs context. Only Skandisk
spelling folds ä/æ and ö/ø. All comparisons retain accents and word boundaries.

roles is indexed by note recipient. An accepted trigger is a reading risk for
that recipient only if where is their country code or "all". Advice about
other countries can be for speakers. A warning or veto never adds an answer.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from export_v2_site_data import DATA_OUT, SITE, compact_entry

RELEASE = SITE / "downloads/v2/skandisk-v2-dictionary.jsonl.gz"
OUTPUT = SITE / "practice/data/evidence.json"
COMMIT = "fa73cad10a42edad363d879de1a5f43a1bd1acc9"
DICTIONARY_SHA256 = "81122a5bd0c162d81d243ff2653e11f7a1a1d67545559a1a0fc7b22c2602b948"
AUDIENCE = {"en": "en", "sv": "sv", "nb": "no", "da": "da"}
NATIVE = ("sv", "nb", "da")

# 0cwa/universal-skandinavian at COMMIT, v2/data/release_audit.json,
# Round 12 errors and borderline_not_counted. The pass verb occurs in both.
ERRORS = {
    "c_c19c762330", "c_83dbfffcd0", "c_beb5541aa0", "c_b663b63c75",
    "c_66b3836434", "c_bc59510fa8", "c_7389366ca5", "c_0862fa04b8",
    "c_370e164d84",
}
BORDERLINE = {
    "c_0d3410df6a", "c_c38e07d506", "c_d353c4e0bb", "c_271135cace",
    "c_394bbf2444", "c_32b87a153f", "c_16e55dad42", "c_12f6c3f63e",
    "c_566cf2d118", "c_c3606eb2f4", "c_8941249e15", "c_370e164d84",
}
HOLD = ERRORS | BORDERLINE

# Omitted or disputed senses in the same audit can make another entry's
# apparently unique cue unsafe. These words only exclude, never add evidence.
CONTEXT_REQUIRED = {
    "sv": {"hålla", "folk", "så", "enhet"},
    "nb": {"da", "når", "se", "så", "stykke", "holde", "norske", "sende",
           "gjøre", "god", "angripe"},
    "da": {"komme", "holde", "mand", "skyde", "udsætte"},
}


def load_release() -> list[dict]:
    """The audit decisions apply only to this exact import."""
    site = json.loads(DATA_OUT.read_bytes())
    compressed = RELEASE.read_bytes()
    if (site["source_commit"] != COMMIT
            or site["source_dictionary_sha256"] != DICTIONARY_SHA256
            or hashlib.sha256(compressed).hexdigest() != DICTIONARY_SHA256):
        raise ValueError("Dictionary changed. Review the release audit before regenerating.")
    rows = [json.loads(line) for line in gzip.decompress(compressed).splitlines()]
    if [compact_entry(row) for row in rows] != site["entries"]:
        raise ValueError("Site entries differ from the audited dictionary")
    ids = {row["id"] for row in rows}
    if len(ids) != len(rows) or not HOLD <= ids:
        raise ValueError("Duplicate canonical ID or missing audited ID")
    return rows


def key(word: str) -> str:
    return unicodedata.normalize("NFC", word.casefold())


def project_key(word: str) -> str:
    return key(word).replace("ä", "æ").replace("ö", "ø")


def indexes(rows: list[dict]):
    """Index competing IDs before any exclusions, including weak witnesses."""
    surfaces = defaultdict(set)
    sources = {lang: defaultdict(set) for lang in AUDIENCE}
    for row in rows:
        cid = row["id"]
        for form in row["accepted_forms"]:
            # Both orthographies have the same project_key, including in slots.
            for word in (form["form"], *form["morphology"]["slots"].values()):
                surfaces[project_key(word)].add(cid)
        for lang, words in row["native_equivalents"].items():
            for word in words:
                sources[lang][key(word)].add(cid)
        # Even a low-frequency competitor can spoil an isolated cue.
        for item in row["filtered_native"]:
            lang = "nb" if item["country"] == "no" else item["country"]
            sources[lang][key(item["word"])].add(cid)

        # A bare "book" competes with "book, reserve", "know" with "know
        # (a fact)", etc. Fragments are blockers only, never prompts.
        gloss = re.sub(r"\([^()]*\)", "", key(row["meaning_en"]))
        for part in re.split(r"[,;/!]| or ", gloss):
            sources["en"][part.strip()].add(cid)
    return surfaces, sources


def witnesses(row: dict, lang: str) -> list[str]:
    """A same-POS sense, not a partial match or just a Danish COR paradigm."""
    direct = {
        w["word"] for w in row["sense_evidence"][lang]
        if w["pos"] == row["pos"] and not w["partial"]
        and w["sense_id"] and not w["sense_id"].startswith("COR.")
    }
    return [word for word in row["native_equivalents"][lang] if word in direct]


def roles(row: dict) -> dict:
    by_recipient = {aud: [] for aud in AUDIENCE.values()}
    for conflict in row["conflicts"]:
        note = {
            "kind": conflict["kind"], "scope": conflict["scope"],
            "trigger": conflict["trigger_form"], "where": conflict["confused_in"],
            "word": conflict["native_word"],
        }
        for aud in conflict["audiences"]:
            by_recipient[aud].append(note)
    return by_recipient


def build(rows: list[dict]) -> dict:
    surfaces, sources = indexes(rows)
    entries = {}
    for row in rows:
        cid = row["id"]
        native = {lang: witnesses(row, lang) for lang in NATIVE}
        notes = roles(row)
        read = {lang: [] for lang in AUDIENCE}
        write = {lang: [] for lang in AUDIENCE}
        entries[cid] = {"hold": cid in HOLD, "read": read, "write": write,
                        "native": native, "roles": notes}

        # Keep audit holds distinct from other reasons to require context.
        if cid in HOLD or row["label"] == "check" or any(
            c["kind"] == "register" and c["scope"] == "accepted" and c["severity"] == "high"
            for c in row["conflicts"]
        ):
            continue

        heads = [f["form"] for f in row["accepted_forms"]
                 if surfaces[project_key(f["form"])] == {cid}]
        for lang, aud in AUDIENCE.items():
            if lang == "en":
                # No English sense inventory. Require one intact, unqualified,
                # unique editorial gloss for either direction. No synonym lists.
                gloss = row["meaning_en"]
                if (not re.fullmatch(r"[A-Za-z]+(?:[ -][A-Za-z]+)*", gloss)
                        or sources["en"][key(gloss)] != {cid}):
                    continue
                write[lang] = [gloss]
            else:
                if not native[lang]:
                    continue
                write[lang] = [
                    word for word in native[lang]
                    if sources[lang][key(word)] == {cid}
                    and key(word) not in CONTEXT_REQUIRED[lang]
                ]
            risks = {project_key(note["trigger"]) for note in notes[aud]
                     if note["scope"] == "accepted" and note["where"] in (aud, "all")}
            read[lang] = [head for head in heads if project_key(head) not in risks]
    return {"source_commit": COMMIT, "entries": entries}


def render(feed: dict) -> bytes:
    return (json.dumps(feed, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="fail if the checked-in feed is stale")
    args = parser.parse_args(argv)
    feed = build(load_release())
    data = render(feed)
    if args.verify:
        if not OUTPUT.is_file() or OUTPUT.read_bytes() != data:
            parser.error("Missing or stale evidence.json. Run scripts/build_practice_evidence.py")
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(data)

    entries = feed["entries"].values()
    print(f"{len(entries)} canonical IDs, {sum(e['hold'] for e in entries)} audit holds")
    print("locale  read  excluded  write  excluded")
    for lang in AUDIENCE:
        read = sum(bool(e["read"][lang]) for e in entries)
        write = sum(bool(e["write"][lang]) for e in entries)
        print(f"{lang:6} {read:5} {len(entries)-read:9} {write:6} {len(entries)-write:9}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
