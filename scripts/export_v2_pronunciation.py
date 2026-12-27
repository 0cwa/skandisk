#!/usr/bin/env python3
"""Export the Skandisk v2 pronunciation guide (`learner-site/data/v2-pronunciation.json`).

Derives the active phoneme inventory, plain-language articulation prompts,
everyday v2 example words, and explicit v2 orthography-to-sound rules directly
from `learner-site/data/v2-dictionary.json`.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "learner-site"
V2_DICT = SITE / "data" / "v2-dictionary.json"
OUT = SITE / "data" / "v2-pronunciation.json"

SCHEMA = "skandisk_v2_pronunciation_guide_v1"

# Every base IPA segment used across v2-dictionary.json (excluding stress/length/syllable marks).
PHONEME_META: list[tuple[str, str, str, str, str]] = [
    # Vowels
    ("i", "vowel", "close front unrounded vowel", "Raise the tongue high and forward; keep the lips unrounded, as in 'tid' /tiː/.", "ɪ is shorter and slightly lower."),
    ("ɪ", "vowel", "near-close near-front unrounded vowel", "Keep the tongue high and forward, slightly more relaxed than /i/, as in 'min' /mɪn/.", "i is higher and usually long (/iː/)."),
    ("e", "vowel", "close-mid front unrounded vowel", "Place the tongue forward at mid-high height with unrounded lips, as in 'del' /deːl/.", "ɛ is more open."),
    ("ɛ", "vowel", "open-mid front unrounded vowel", "Lower the front of the tongue to a mid-low position, as in 'den' /dɛn/.", "e is higher; æ is more open."),
    ("æ", "vowel", "near-open front unrounded vowel", "Open the mouth wider than for /ɛ/ with the tongue forward, as in 'være' /ˈvæː.rə/.", "ɛ is slightly higher; ɑ is further back."),
    ("y", "vowel", "close front rounded vowel", "Say /i/ with the tongue high and forward, then round the lips tightly, as in 'by' /byː/.", "i has unrounded lips; ʉ is central."),
    ("ʏ", "vowel", "near-close near-front rounded vowel", "Slightly more relaxed and shorter than /y/, with rounded lips, as in 'høj' /hœʏ/.", "y is higher and usually long."),
    ("ø", "vowel", "close-mid front rounded vowel", "Say /e/ with the tongue forward, then round the lips, as in 'dø' /døː/.", "œ is slightly more open; o is back."),
    ("œ", "vowel", "open-mid front rounded vowel", "Say /ɛ/ with rounded lips, as in 'høj' /hœʏ/ or 'større' /ˈstœ.rə/.", "ø is higher; ɔ is back."),
    ("ʉ", "vowel", "close central rounded vowel", "Raise the tongue high near the center of the mouth with rounded lips, as in 'hus' /hʉːs/ or 'hun' /hʉn/.", "u is further back; y is further front."),
    ("u", "vowel", "close back rounded vowel", "Raise the back of the tongue high and round the lips tightly, as in 'bo' /buː/.", "ʊ is slightly lower; ʉ is central."),
    ("ʊ", "vowel", "near-close near-back rounded vowel", "Back rounded vowel, slightly more relaxed than /u/, as in 'hos' /hʊs/.", "u is higher; ɔ is more open."),
    ("o", "vowel", "close-mid back rounded vowel", "Mid-high back vowel with rounded lips, as in 'på' /poː/ or 'så' /soː/.", "ɔ is more open; u is higher."),
    ("ɔ", "vowel", "open-mid back rounded vowel", "Mid-low back vowel with rounded lips, as in 'komme' /ˈkɔ.mə/.", "o is higher; ɑ is unrounded."),
    ("ɑ", "vowel", "open back unrounded vowel", "Open the mouth wide with the tongue low and slightly back, as in 'dag' /dɑːɡ/.", "ɔ is rounded and slightly higher."),
    ("ə", "vowel", "mid central unstressed vowel (schwa)", "Relax the tongue in the middle of the mouth for unstressed endings, as in 'bare' /ˈbɑː.rə/.", "Never carries main stress."),
    # Consonants
    ("p", "consonant", "voiceless bilabial stop", "Close both lips and release a crisp puff of air, as in 'på' /poː/.", "b is voiced."),
    ("b", "consonant", "voiced bilabial stop", "Close both lips and release with voice, as in 'bok' /buːk/.", "p is voiceless."),
    ("t", "consonant", "voiceless alveolar stop", "Touch the tongue tip behind the upper teeth and release cleanly, as in 'tid' /tiː/.", "d is voiced."),
    ("d", "consonant", "voiced alveolar stop", "Touch the tongue tip behind the upper teeth with voice, as in 'dag' /dɑːɡ/.", "Clear stop — Danish soft d [ð] is not required."),
    ("k", "consonant", "voiceless velar stop", "Raise the back of the tongue to the soft palate, as in 'kan' /kɑn/. Before front vowels in native words, see soft k (/kj/).", "ɡ is voiced."),
    ("ɡ", "consonant", "voiced velar stop", "Raise the back of the tongue to the soft palate with voice, as in 'god' /ɡuː/. Before front vowels in native words, see soft g (/j/).", "k is voiceless."),
    ("f", "consonant", "voiceless labiodental fricative", "Rest the upper teeth lightly on the lower lip and blow air through, as in 'få' /foː/.", "v is voiced."),
    ("v", "consonant", "voiced labiodental fricative", "Same lip position as /f/, adding voice, as in 'vann' /vɑn/.", "f is voiceless."),
    ("s", "consonant", "voiceless alveolar fricative", "Hiss air past the tongue tip near the ridge behind the upper teeth, as in 'se' /seː/.", "ʃ is farther back with slight lip rounding."),
    ("ʃ", "consonant", "voiceless postalveolar fricative", "Pull the tongue slightly back from /s/ with gentle lip rounding ('sh'), used for native sk before front vowels and sj/skj, as in 'skje' /ʃeː/.", "Accepted variant [sk] in sk+e/æ words; loans keep hard /sk/."),
    ("h", "consonant", "voiceless glottal fricative", "Exhale gently with an open throat before a vowel, as in 'hus' /hʉːs/.", "Silent before v/j in words like 'hvad' /vɑːd/ and 'hjem' /jɛm/."),
    ("m", "consonant", "bilabial nasal", "Close both lips and let sound resonate through the nose, as in 'min' /mɪn/.", "n uses the tongue tip."),
    ("n", "consonant", "alveolar nasal", "Touch the tongue tip behind the upper teeth and let sound resonate through the nose, as in 'ni' /niː/.", "ŋ uses the back of the tongue."),
    ("ŋ", "consonant", "velar nasal", "Raise the back of the tongue as for /ɡ/ and resonate through the nose ('ng'), as in 'lang' /lɑŋ/.", "No hard /ɡ/ release at the end."),
    ("l", "consonant", "alveolar lateral approximant", "Touch the tongue tip behind the upper teeth and let air pass along the sides, as in 'liv' /liːv/.", "Keep it clear rather than dark."),
    ("r", "consonant", "rhotic (tap or trill)", "A light alveolar tap or trill is the Norwegian-anchored default, as in 'rett' /rɛt/.", "Uvular /ʁ/ (Danish/southern Swedish) is equally understood."),
    ("j", "consonant", "palatal approximant", "Raise the middle of the tongue close to the hard palate (English 'y' in 'yes'), as in 'ja' /jɑː/ and soft g in 'ge' /jeː/.", "Also forms /kj/ for soft k (as in 'køre' /ˈkjøː.rə/)."),
]

V2_RULES = [
    {
        "id": "anchor",
        "title": "Norwegian-anchored clear pronunciation",
        "rule": "Every Skandisk v2 word has one clearly articulated, Norwegian-anchored IPA target. Neither Swedish/Norwegian tonal pitch accent nor Danish stød is required.",
        "examples": ["dag /ˈdɑːɡ/", "tid /ˈtiː/", "hus /ˈhʉːs/"],
    },
    {
        "id": "orthography",
        "title": "å æ ø and å ä ö are pronounced the same",
        "rule": "Whether a word is written with Norwegian/Danish å æ ø or Swedish å ä ö (e.g. køre / köre, være / väre), its pronunciation is identical.",
        "examples": ["køre · köre /ˈkjøː.rə/", "være · väre /ˈvæː.rə/", "dø · dö /ˈdøː/"],
    },
    {
        "id": "soft-k",
        "title": "Soft k before front vowels: /kj/ (accepted: [ç, ɕ, kʲ])",
        "rule": "In native words, k before i, y, ø/ö, or ei/øy is pronounced /kj/. Norwegian [ç], Swedish [ɕ], and palatalized [kʲ] are all accepted speaker variants.",
        "examples": ["køre /ˈkjøː.rə/", "købe /ˈkjøː.bə/", "kende /ˈkjɛ.nə/"],
    },
    {
        "id": "soft-g",
        "title": "Soft g before front vowels: /j/ (accepted: [ɡ])",
        "rule": "In native words, g before i, y, ø/ö, or ei/øy is pronounced /j/. Hard [ɡ] is an accepted speaker variant.",
        "examples": ["gøre /ˈjøː.rə/", "ge /ˈjeː/", "gjerne /ˈjær.nə/"],
    },
    {
        "id": "soft-sk",
        "title": "Native sk + front vowel: /ʃ/ (loans stay hard /sk/)",
        "rule": "Native words with sk before e/æ/i/y/ø/øy use /ʃ/ (with [sk] accepted in sk+e/æ). International loanwords keep hard /sk/.",
        "examples": ["skip /ˈʃiːp/", "skje /ˈʃeː/", "skepsis (loan, hard /sk/)"],
    },
    {
        "id": "length-stress",
        "title": "Stress and vowel length",
        "rule": "ˈ marks primary stress, ˌ marks secondary stress, and ː marks a long vowel. Unstressed final -e is pronounced as schwa /ə/.",
        "examples": ["bare /ˈbɑː.rə/", "forstå /fɔrˈstoː/", "morgenmad /ˈmɔr.ɡənˌmɑːd/"],
    },
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def resolve_concept_id(cid: str, aliases: dict[str, str]) -> str:
    return aliases.get(cid, cid)


def pick_examples(
    entries: list[dict],
    symbol: str,
    limit: int = 3,
    aliases: dict[str, str] | None = None,
) -> list[dict]:
    found = []
    alias_map = aliases or {}
    for entry in entries:
        ipa = entry["af"][0]["ipa"]
        if symbol not in ipa:
            continue
        # Prefer short, everyday, unambiguous words with clear spelling.
        if " " in entry["f"] or len(entry["f"]) > 12:
            continue
        found.append({
            "id": resolve_concept_id(entry["id"], alias_map),
            "form": entry["f"],
            "a_o": entry.get("o") or entry["f"],
            "meaning": entry["m"],
            "ipa": ipa,
            "rank": entry["r"],
        })
        if len(found) >= limit:
            break
    return found


def export() -> dict:
    payload = json.loads(V2_DICT.read_text("utf-8"))
    entries = payload["entries"]
    aliases = payload.get("aliases") or {}

    used_symbols = {
        ch
        for entry in entries
        for af in entry["af"]
        for ch in af["ipa"]
        if ch not in {"ˈ", "ˌ", "ː", ".", " "}
    }
    meta_symbols = {row[0] for row in PHONEME_META}
    missing = sorted(used_symbols - meta_symbols)
    if missing:
        raise ValueError(f"PHONEME_META is missing v2 IPA symbols: {missing}")

    categories = []
    for ipa, kind, plain_name, how_to_make, compare in PHONEME_META:
        count = sum(1 for entry in entries if ipa in entry["af"][0]["ipa"])
        if count == 0:
            continue
        categories.append({
            "id": f"ipa-{ipa}",
            "ipa": ipa,
            "type": kind,
            "plain_name": plain_name,
            "how_to_make": how_to_make,
            "common_confusion": compare,
            "word_count": count,
            "examples": pick_examples(entries, ipa, limit=3, aliases=aliases),
        })

    out_payload = {
        "schema": SCHEMA,
        "source_dictionary_sha256": payload["source_dictionary_sha256"],
        "claim_boundary": (
            "Norwegian-anchored clear IPA guide derived from the Skandisk v2 dictionary "
            f"({len(entries):,} concepts). IPA targets and synthetic Piper TTS clips are automated "
            "model_proposed drafts and have not yet been validated by native listeners."
        ),
        "rules": V2_RULES,
        "categories": categories,
        "counts": {
            "concepts": len(entries),
            "phonemes": len(categories),
            "vowels": sum(1 for c in categories if c["type"] == "vowel"),
            "consonants": sum(1 for c in categories if c["type"] == "consonant"),
        },
    }
    out_bytes = (json.dumps(out_payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    OUT.write_bytes(out_bytes)
    return {"path": OUT.relative_to(ROOT).as_posix(), "bytes": len(out_bytes), "sha256": sha256_bytes(out_bytes), **out_payload["counts"]}


if __name__ == "__main__":
    print(json.dumps(export(), indent=2, sort_keys=True))
