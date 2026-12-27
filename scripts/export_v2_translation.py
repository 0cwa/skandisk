#!/usr/bin/env python3
"""Export the Skandisk v2 translation bundle (`learner-site/data/v2-translation.json`).

Reads the verified `universal-skandinavian/v2/release/dictionary.jsonl.gz` AND
the native Swedish (SALDOm), Danish (COR), and Norwegian Bokmål (UiB Ordbank)
morphology lexicons via `v2.sources` so every inflected SV/DA/NB surface form
maps directly to its matching Skandisk v2 inflected slot, alongside full English
gloss lookup and closed-class grammar tables for controlled sentence translation.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_USCAN = ROOT.parent / "universal-skandinavian"
OUT = ROOT / "learner-site" / "data" / "v2-translation.json"
SCHEMA = "skandisk_v2_translation_v1"

# Map native morphology keys (in sv_lex / da_lex / nb_art) -> v2 slot name.
SLOT_MAP_N = {
    "sg_ind": "sg_ind", "sg_def": "sg_def", "pl_ind": "pl_ind", "pl_def": "pl_def",
}
SLOT_MAP_V = {
    "inf": "infinitive", "pres": "present", "past": "past", "sup": "supine",
    "imp": "imperative", "prespart": "present_participle", "pastpart": "past_participle",
    "pass": "passive_infinitive", "pass_pres": "passive_present",
}
SLOT_MAP_A = {
    "common": "common", "neut": "neuter", "pl": "plural", "def": "definite",
    "comp": "comparative", "sup": "superlative",
}

# Closed-class pronoun/determiner/function mappings not fully covered by open-class lexicons.
CLOSED_MAPPINGS: list[tuple[str, str, str, str, str, str, str]] = [
    # (lang, src_lower, target_form, pos, slot, concept_id, meaning)
    # Pronouns: subject / object / possessive
    ("sv", "jag", "jeg", "PD", "subject", "c_4dd670873b", "I"),
    ("sv", "mig", "mig", "PD", "object", "c_4dd670873b", "me"),
    ("sv", "mej", "mig", "PD", "object", "c_4dd670873b", "me"),
    ("sv", "du", "du", "PD", "subject", "c_d9c26afeac", "you (singular)"),
    ("sv", "dig", "dig", "PD", "object", "c_d9c26afeac", "you (singular, object)"),
    ("sv", "dej", "dig", "PD", "object", "c_d9c26afeac", "you (singular, object)"),
    ("sv", "han", "han", "PD", "subject", "c_f244be733d", "he"),
    ("sv", "honom", "ham", "PD", "object", "c_f244be733d", "him"),
    ("sv", "hans", "hans", "PD", "possessive_common", "c_f244be733d", "his"),
    ("sv", "hon", "hun", "PD", "subject", "c_10f18d4253", "she"),
    ("sv", "henne", "henne", "PD", "object", "c_10f18d4253", "her"),
    ("sv", "hennes", "hennes", "PD", "possessive_common", "c_10f18d4253", "her (possessive)"),
    ("sv", "vi", "vi", "PD", "subject", "c_37695f611e", "we"),
    ("sv", "oss", "oss", "PD", "object", "c_fb0c99fdd8", "us"),
    ("sv", "ni", "ni", "PD", "subject", "c_d5ff0da277", "you (plural, subject)"),
    ("sv", "er", "jer", "PD", "object", "c_2cd4337856", "you (plural, object)"),
    ("sv", "er", "jeres", "PD", "possessive_common", "c_8ae730c399", "your (plural)"),
    ("sv", "ert", "jeres", "PD", "possessive_neuter", "c_8ae730c399", "your (plural)"),
    ("sv", "era", "jeres", "PD", "possessive_plural", "c_8ae730c399", "your (plural)"),
    ("sv", "de", "de", "PD", "subject", "c_cd94943aaa", "they"),
    ("sv", "dem", "dem", "PD", "object", "c_1c69515f2d", "them"),
    ("sv", "dom", "de", "PD", "subject", "c_cd94943aaa", "they"),
    ("sv", "dom", "dem", "PD", "object", "c_1c69515f2d", "them"),
    ("sv", "deras", "deres", "PD", "possessive_common", "c_cd94943aaa", "their"),
    ("sv", "sig", "sig", "PD", "reflexive", "c_6c55beb3f6", "oneself"),
    ("sv", "vår", "vår", "PD", "possessive_common", "c_c6c5d671d9", "our"),
    ("sv", "vårt", "vårt", "PD", "possessive_neuter", "c_c6c5d671d9", "our"),
    ("sv", "våra", "våre", "PD", "possessive_plural", "c_c6c5d671d9", "our"),
    ("sv", "min", "min", "PD", "possessive_common", "c_87e12ff092", "my"),
    ("sv", "mitt", "mitt", "PD", "possessive_neuter", "c_87e12ff092", "my"),
    ("sv", "mina", "mine", "PD", "possessive_plural", "c_87e12ff092", "my"),
    ("sv", "din", "din", "PD", "possessive_common", "c_9719f2c907", "your (singular)"),
    ("sv", "ditt", "ditt", "PD", "possessive_neuter", "c_9719f2c907", "your (singular)"),
    ("sv", "dina", "dine", "PD", "possessive_plural", "c_9719f2c907", "your (singular)"),
    ("sv", "sin", "sin", "PD", "possessive_common", "c_3de1336555", "one's own"),
    ("sv", "sitt", "sitt", "PD", "possessive_neuter", "c_3de1336555", "one's own"),
    ("sv", "sina", "sine", "PD", "possessive_plural", "c_3de1336555", "one's own"),
    ("sv", "en", "en", "PD", "article_c", "c_03968a1de5", "a, an (common)"),
    ("sv", "ett", "et", "PD", "article_n", "c_03968a1de5", "a, an (neuter)"),
    ("sv", "den", "den", "PD", "subject", "c_d9a8a2b835", "it, that (common)"),
    ("sv", "det", "det", "PD", "subject", "c_a659b3999b", "it, that (neuter)"),
    ("sv", "inte", "ikke", "ADV", "negation", "c_1bc7fdfc19", "not"),
    ("sv", "ej", "ikke", "ADV", "negation", "c_1bc7fdfc19", "not"),
    ("sv", "att", "at", "CONJ", "subordinator", "c_345e3b188c", "that / to"),
    ("sv", "och", "og", "CONJ", "base", "c_f7e885aeee", "and"),
    ("sv", "vem", "hvem", "PD", "wh_subject", "c_a2c486f8ca", "who"),
    ("sv", "vad", "hvad", "PD", "wh_object", "c_961c7a0643", "what"),
    ("sv", "var", "hvor", "ADV", "wh_adverb", "c_0048fe22ab", "where"),
    ("sv", "när", "når", "ADV", "wh_adverb", "c_02e66faa31", "when"),
    ("sv", "i dag", "i dag", "ADV", "time", "c_127242c634", "today"),
    ("sv", "idag", "i dag", "ADV", "time", "c_127242c634", "today"),
    ("sv", "i går", "i går", "ADV", "time", "c_67e9d5280b", "yesterday"),
    ("sv", "igår", "i går", "ADV", "time", "c_67e9d5280b", "yesterday"),
    ("sv", "i morgon", "i morgen", "ADV", "time", "c_6504782f8a", "tomorrow"),
    ("sv", "imorgon", "i morgen", "ADV", "time", "c_6504782f8a", "tomorrow"),
    ("sv", "innan", "innen", "PREP", "base", "c_ff39f09aeb", "before"),
    ("sv", "före", "innen", "PREP", "base", "c_ff39f09aeb", "before"),
    # Danish
    ("da", "jeg", "jeg", "PD", "subject", "c_4dd670873b", "I"),
    ("da", "mig", "mig", "PD", "object", "c_4dd670873b", "me"),
    ("da", "du", "du", "PD", "subject", "c_d9c26afeac", "you (singular)"),
    ("da", "dig", "dig", "PD", "object", "c_d9c26afeac", "you (singular, object)"),
    ("da", "han", "han", "PD", "subject", "c_f244be733d", "he"),
    ("da", "ham", "ham", "PD", "object", "c_f244be733d", "him"),
    ("da", "hans", "hans", "PD", "possessive_common", "c_f244be733d", "his"),
    ("da", "hun", "hun", "PD", "subject", "c_10f18d4253", "she"),
    ("da", "hende", "henne", "PD", "object", "c_10f18d4253", "her"),
    ("da", "hendes", "hennes", "PD", "possessive_common", "c_10f18d4253", "her (possessive)"),
    ("da", "vi", "vi", "PD", "subject", "c_37695f611e", "we"),
    ("da", "os", "oss", "PD", "object", "c_fb0c99fdd8", "us"),
    ("da", "i", "ni", "PD", "subject", "c_d5ff0da277", "you (plural, subject)"),
    ("da", "jer", "jer", "PD", "object", "c_2cd4337856", "you (plural, object)"),
    ("da", "jeres", "jeres", "PD", "possessive_common", "c_8ae730c399", "your (plural)"),
    ("da", "de", "de", "PD", "subject", "c_cd94943aaa", "they"),
    ("da", "dem", "dem", "PD", "object", "c_1c69515f2d", "them"),
    ("da", "deres", "deres", "PD", "possessive_common", "c_cd94943aaa", "their"),
    ("da", "sig", "sig", "PD", "reflexive", "c_6c55beb3f6", "oneself"),
    ("da", "vores", "vår", "PD", "possessive_common", "c_c6c5d671d9", "our"),
    ("da", "vor", "vår", "PD", "possessive_common", "c_c6c5d671d9", "our"),
    ("da", "vort", "vårt", "PD", "possessive_neuter", "c_c6c5d671d9", "our"),
    ("da", "vore", "våre", "PD", "possessive_plural", "c_c6c5d671d9", "our"),
    ("da", "min", "min", "PD", "possessive_common", "c_87e12ff092", "my"),
    ("da", "mit", "mitt", "PD", "possessive_neuter", "c_87e12ff092", "my"),
    ("da", "mine", "mine", "PD", "possessive_plural", "c_87e12ff092", "my"),
    ("da", "din", "din", "PD", "possessive_common", "c_9719f2c907", "your (singular)"),
    ("da", "dit", "ditt", "PD", "possessive_neuter", "c_9719f2c907", "your (singular)"),
    ("da", "dine", "dine", "PD", "possessive_plural", "c_9719f2c907", "your (singular)"),
    ("da", "sin", "sin", "PD", "possessive_common", "c_3de1336555", "one's own"),
    ("da", "sit", "sitt", "PD", "possessive_neuter", "c_3de1336555", "one's own"),
    ("da", "sine", "sine", "PD", "possessive_plural", "c_3de1336555", "one's own"),
    ("da", "en", "en", "PD", "article_c", "c_03968a1de5", "a, an (common)"),
    ("da", "et", "et", "PD", "article_n", "c_03968a1de5", "a, an (neuter)"),
    ("da", "den", "den", "PD", "subject", "c_d9a8a2b835", "it, that (common)"),
    ("da", "det", "det", "PD", "subject", "c_a659b3999b", "it, that (neuter)"),
    ("da", "ikke", "ikke", "ADV", "negation", "c_1bc7fdfc19", "not"),
    ("da", "at", "at", "CONJ", "subordinator", "c_345e3b188c", "that / to"),
    ("da", "og", "og", "CONJ", "base", "c_f7e885aeee", "and"),
    ("da", "hvem", "hvem", "PD", "wh_subject", "c_a2c486f8ca", "who"),
    ("da", "hvad", "hvad", "PD", "wh_object", "c_961c7a0643", "what"),
    ("da", "hvor", "hvor", "ADV", "wh_adverb", "c_0048fe22ab", "where"),
    ("da", "hvornår", "når", "ADV", "wh_adverb", "c_02e66faa31", "when"),
    ("da", "i dag", "i dag", "ADV", "time", "c_127242c634", "today"),
    ("da", "i går", "i går", "ADV", "time", "c_67e9d5280b", "yesterday"),
    ("da", "i morgen", "i morgen", "ADV", "time", "c_6504782f8a", "tomorrow"),
    ("da", "inden", "innen", "PREP", "base", "c_ff39f09aeb", "before"),
    ("da", "før", "innen", "PREP", "base", "c_ff39f09aeb", "before"),
    # Norwegian Bokmål
    ("nb", "jeg", "jeg", "PD", "subject", "c_4dd670873b", "I"),
    ("nb", "meg", "mig", "PD", "object", "c_4dd670873b", "me"),
    ("nb", "du", "du", "PD", "subject", "c_d9c26afeac", "you (singular)"),
    ("nb", "deg", "dig", "PD", "object", "c_d9c26afeac", "you (singular, object)"),
    ("nb", "han", "han", "PD", "subject", "c_f244be733d", "he"),
    ("nb", "ham", "ham", "PD", "object", "c_f244be733d", "him"),
    ("nb", "hans", "hans", "PD", "possessive_common", "c_f244be733d", "his"),
    ("nb", "hun", "hun", "PD", "subject", "c_10f18d4253", "she"),
    ("nb", "henne", "henne", "PD", "object", "c_10f18d4253", "her"),
    ("nb", "hennes", "hennes", "PD", "possessive_common", "c_10f18d4253", "her (possessive)"),
    ("nb", "vi", "vi", "PD", "subject", "c_37695f611e", "we"),
    ("nb", "oss", "oss", "PD", "object", "c_fb0c99fdd8", "us"),
    ("nb", "dere", "ni", "PD", "subject", "c_d5ff0da277", "you (plural, subject)"),
    ("nb", "dere", "jer", "PD", "object", "c_2cd4337856", "you (plural, object)"),
    ("nb", "deres", "jeres", "PD", "possessive_common", "c_8ae730c399", "your (plural)"),
    ("nb", "deres", "deres", "PD", "possessive_common", "c_cd94943aaa", "their"),
    ("nb", "de", "de", "PD", "subject", "c_cd94943aaa", "they"),
    ("nb", "dem", "dem", "PD", "object", "c_1c69515f2d", "them"),
    ("nb", "seg", "sig", "PD", "reflexive", "c_6c55beb3f6", "oneself"),
    ("nb", "vår", "vår", "PD", "possessive_common", "c_c6c5d671d9", "our"),
    ("nb", "vårt", "vårt", "PD", "possessive_neuter", "c_c6c5d671d9", "our"),
    ("nb", "våre", "våre", "PD", "possessive_plural", "c_c6c5d671d9", "our"),
    ("nb", "min", "min", "PD", "possessive_common", "c_87e12ff092", "my"),
    ("nb", "mitt", "mitt", "PD", "possessive_neuter", "c_87e12ff092", "my"),
    ("nb", "mine", "mine", "PD", "possessive_plural", "c_87e12ff092", "my"),
    ("nb", "din", "din", "PD", "possessive_common", "c_9719f2c907", "your (singular)"),
    ("nb", "ditt", "ditt", "PD", "possessive_neuter", "c_9719f2c907", "your (singular)"),
    ("nb", "dine", "dine", "PD", "possessive_plural", "c_9719f2c907", "your (singular)"),
    ("nb", "sin", "sin", "PD", "possessive_common", "c_3de1336555", "one's own"),
    ("nb", "sitt", "sitt", "PD", "possessive_neuter", "c_3de1336555", "one's own"),
    ("nb", "sine", "sine", "PD", "possessive_plural", "c_3de1336555", "one's own"),
    ("nb", "en", "en", "PD", "article_c", "c_03968a1de5", "a, an (common)"),
    ("nb", "ei", "en", "PD", "article_c", "c_03968a1de5", "a, an (common)"),
    ("nb", "et", "et", "PD", "article_n", "c_03968a1de5", "a, an (neuter)"),
    ("nb", "den", "den", "PD", "subject", "c_d9a8a2b835", "it, that (common)"),
    ("nb", "det", "det", "PD", "subject", "c_a659b3999b", "it, that (neuter)"),
    ("nb", "ikke", "ikke", "ADV", "negation", "c_1bc7fdfc19", "not"),
    ("nb", "at", "at", "CONJ", "subordinator", "c_345e3b188c", "that"),
    ("nb", "å", "at", "CONJ", "infinitive_marker", "c_345e3b188c", "to (infinitive)"),
    ("nb", "og", "og", "CONJ", "base", "c_f7e885aeee", "and"),
    ("nb", "hvem", "hvem", "PD", "wh_subject", "c_a2c486f8ca", "who"),
    ("nb", "hva", "hvad", "PD", "wh_object", "c_961c7a0643", "what"),
    ("nb", "hvor", "hvor", "ADV", "wh_adverb", "c_0048fe22ab", "where"),
    ("nb", "når", "når", "ADV", "wh_adverb", "c_02e66faa31", "when"),
    ("nb", "i dag", "i dag", "ADV", "time", "c_127242c634", "today"),
    ("nb", "i går", "i går", "ADV", "time", "c_67e9d5280b", "yesterday"),
    ("nb", "i morgen", "i morgen", "ADV", "time", "c_6504782f8a", "tomorrow"),
    ("nb", "innen", "innen", "PREP", "base", "c_ff39f09aeb", "before"),
    ("nb", "før", "innen", "PREP", "base", "c_ff39f09aeb", "before"),
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def clean_english_terms(meaning: str) -> list[str]:
    """Extract clean lookup keys from an English gloss string."""
    raw = re.sub(r"\([^)]*\)", "", meaning)
    parts = re.split(r"[;,/]", raw)
    out = []
    for p in parts:
        t = re.sub(r"\s+", " ", p).strip().lower()
        if not t or len(t) > 40:
            continue
        if t.startswith("to ") and len(t) > 3:
            t = t[3:]
        if t and t not in out:
            out.append(t)
    return out


def index_native_lexicons(uscan_dir: Path) -> dict[str, dict[tuple[str, str], list[dict[str, list[str]]]]]:
    sys.path.insert(0, str(uscan_dir))
    from v2 import sources
    data = sources.load("sv_lex", "da_lex", "nb_art")
    idx: dict[str, dict[tuple[str, str], list[dict[str, list[str]]]]] = {
        "sv": defaultdict(list),
        "da": defaultdict(list),
        "nb": defaultdict(list),
    }
    for lang, key in (("sv", "sv_lex"), ("da", "da_lex"), ("nb", "nb_art")):
        for row in data[key]:
            lemma, pos = row[0], row[1]
            forms = row[4] if len(row) > 4 and isinstance(row[4], dict) else {}
            idx[lang][(lemma.lower(), pos)].append(forms)
    return idx


def collect_slot_map(pos: str) -> dict[str, str]:
    if pos == "N":
        return SLOT_MAP_N
    if pos == "V":
        return SLOT_MAP_V
    if pos == "A":
        return SLOT_MAP_A
    return {}


def build_time_phrases(entries: list[dict], cid_to_idx: dict[str, int]) -> dict[str, dict[str, str]]:
    """Build controlled time/place phrase tables, deriving the 'sometimes' target from c_f7bcd6dce3."""
    sometimes_idx = cid_to_idx.get("c_f7bcd6dce3")
    sometimes = entries[sometimes_idx]["primary_form"] if sometimes_idx is not None else "af og til"
    return {
        "sv": {"i dag": "i dag", "idag": "i dag", "i går": "i går", "igår": "i går", "i morgon": "i morgen", "imorgon": "i morgen", "nu": "nu", "alltid": "alltid", "aldrig": "aldrig", "ofta": "ofte", "snart": "snart", "ibland": sometimes, "då och då": sometimes, "sedan": "siden", "här": "her", "där": "der", "hemma": "hjemme"},
        "da": {"i dag": "i dag", "i går": "i går", "i morgen": "i morgen", "nu": "nu", "altid": "alltid", "aldrig": "aldrig", "ofte": "ofte", "snart": "snart", "nogle gange": sometimes, "af og til": sometimes, "siden": "siden", "her": "her", "der": "der", "hjemme": "hjemme"},
        "nb": {"i dag": "i dag", "i går": "i går", "i morgen": "i morgen", "nå": "nu", "alltid": "alltid", "aldri": "aldrig", "ofte": "ofte", "snart": "snart", "av og til": sometimes, "noen ganger": sometimes, "siden": "siden", "her": "her", "der": "der", "hjemme": "hjemme"},
    }


def export(uscan_dir: Path, source_commit: str) -> dict:
    release_dir = uscan_dir / "v2" / "release"
    dict_gz = release_dir / "dictionary.jsonl.gz"
    summary_path = release_dir / "summary.json"
    summary = json.loads(summary_path.read_text("utf-8"))
    audit = summary.get("audit") or {}
    if not audit.get("independent") or not audit.get("passed") or audit.get("stale_rows"):
        raise ValueError("Refusing to export v2 translation data without a passing clean independent audit")

    entries = [
        json.loads(line)
        for line in gzip.decompress(dict_gz.read_bytes()).decode("utf-8").splitlines()
        if line.strip()
    ]
    native_idx = index_native_lexicons(uscan_dir)

    # Compact concept table indexed by concept id (or integer index).
    # Each concept: [id, rank, pos, primary_form, a_o_form, meaning_en, ipa, sv_list, da_list, nb_list, label, has_conflicts]
    concepts = []
    cid_to_idx: dict[str, int] = {}
    aliases: dict[str, str] = {}
    for idx, e in enumerate(entries):
        cid = e["id"]
        cid_to_idx[cid] = idx
        for alias_id in e.get("aliases") or ():
            cid_to_idx[alias_id] = idx
            aliases[alias_id] = cid
        af0 = e["accepted_forms"][0]
        a_o = e["orthographies"]["a_o"]
        concepts.append({
            "id": cid,
            "r": e["release_rank"],
            "p": e["pos"],
            "f": e["primary_form"],
            "o": "" if a_o == e["primary_form"] else a_o,
            "m": e["meaning_en"],
            "ipa": af0["project_ipa"],
            "ne": e["native_equivalents"],
            "l": e["label"],
            "cf": len(e.get("conflicts") or ()),
        })

    # Per-language surface -> list of compact entries: [target_form, pos, slot, concept_idx]
    # Deduplicated and ranked by concept frequency rank!
    lang_maps: dict[str, dict[str, list[tuple[int, str, str, str, int]]]] = {
        "sv": defaultdict(list),
        "da": defaultdict(list),
        "nb": defaultdict(list),
        "en": defaultdict(list),
    }
    seen_key: dict[str, set[tuple[str, str, str, str, int]]] = {
        k: set() for k in lang_maps
    }

    def add_mapping(lang: str, src: str, target: str, pos: str, slot: str, cidx: int, priority: int) -> None:
        s = re.sub(r"\s+", " ", src.strip().lower())
        if not s or not target:
            return
        k = (s, target, pos, slot, cidx)
        if k in seen_key[lang]:
            return
        seen_key[lang].add(k)
        lang_maps[lang][s].append((priority, target, pos, slot, cidx))

    # 1. Add high-priority closed-class mappings first (priority 0).
    for lang, src, target, pos, slot, cid, _ in CLOSED_MAPPINGS:
        cidx = cid_to_idx.get(cid)
        if cidx is None:
            continue
        add_mapping(lang, src, target, pos, slot, cidx, priority=0)

    # 2. Add every v2 concept's native equivalents + native inflected forms!
    for cidx, e in enumerate(entries):
        pos = e["pos"]
        rank = e["release_rank"]
        af0 = e["accepted_forms"][0]
        slots = af0["morphology"]["slots"]
        primary = e["primary_form"]
        slot_map = collect_slot_map(pos)

        base_slot = "infinitive" if pos == "V" else "sg_ind" if pos == "N" else "common" if pos == "A" else "base"

        for lang in ("sv", "da", "nb"):
            native_words = e["native_equivalents"].get(lang) or []
            for nw in native_words:
                nw_l = nw.strip().lower()
                if not nw_l:
                    continue
                # Direct lemma -> base slot
                target_base = slots.get(base_slot) or primary
                add_mapping(lang, nw_l, target_base, pos, base_slot, cidx, priority=10 + rank)

                # Look up inflected forms in the source lexicon!
                if slot_map:
                    paradigms = native_idx[lang].get((nw_l, pos)) or []
                    for para in paradigms:
                        for native_key, v2_slot in slot_map.items():
                            target_form = slots.get(v2_slot)
                            if not target_form:
                                continue
                            for inflected in para.get(native_key) or ():
                                if not inflected or " " in inflected:
                                    continue
                                add_mapping(lang, inflected, target_form, pos, v2_slot, cidx, priority=20 + rank)
                        # Also add regular genitive -s for nouns if sg_def/pl_ind/pl_def present
                        if pos == "N":
                            for native_key, gen_slot in (
                                ("sg_def", "gen_sg_def"),
                                ("pl_ind", "gen_pl_ind"),
                                ("pl_def", "gen_pl_def"),
                            ):
                                target_gen = slots.get(gen_slot)
                                if not target_gen:
                                    continue
                                for inflected in para.get(native_key) or ():
                                    if inflected and " " not in inflected and not inflected.endswith(("s", "x", "z")):
                                        add_mapping(lang, inflected + "s", target_gen, pos, gen_slot, cidx, priority=30 + rank)

        # 3. English gloss lookup
        for term in clean_english_terms(e["meaning_en"]):
            add_mapping("en", term, primary, pos, base_slot, cidx, priority=10 + rank)

    # Sort each surface's candidates by priority (closed-class first, then most frequent concept)
    # and cap noisy ambiguous lists at 8 entries while keeping all distinct target forms.
    final_maps: dict[str, dict[str, list[list]]] = {}
    stats = {}
    for lang, bucket in lang_maps.items():
        compiled = {}
        total_pairs = 0
        for src in sorted(bucket.keys()):
            rows = sorted(bucket[src], key=lambda item: (item[0], item[4], item[1]))
            # Deduplicate identical (target, pos, slot) keeping highest-priority concept
            dedup = []
            seen_tps = set()
            for prio, target, pos, slot, cidx in rows:
                tps = (target, pos, slot)
                if tps in seen_tps:
                    continue
                seen_tps.add(tps)
                dedup.append([target, pos, slot, cidx])
                if len(dedup) >= 8:
                    break
            compiled[src] = dedup
            total_pairs += len(dedup)
        final_maps[lang] = compiled
        stats[lang] = {"surfaces": len(compiled), "mappings": total_pairs}

    # Build grammar metadata sets for controlled sentence translation
    modals = {
        "sv": {"kan": "kan", "kunde": "kunne", "vill": "vil", "ville": "ville", "ska": "skal", "skall": "skal", "skulle": "skulle", "måste": "må", "bör": "bør", "borde": "burde"},
        "da": {"kan": "kan", "kunne": "kunne", "vil": "vil", "ville": "ville", "skal": "skal", "skulle": "skulle", "må": "må", "måtte": "måtte", "bør": "bør", "burde": "burde"},
        "nb": {"kan": "kan", "kunne": "kunne", "vil": "vil", "ville": "ville", "skal": "skal", "skulle": "skulle", "må": "må", "måtte": "måtte", "bør": "bør", "burde": "burde"},
    }
    auxiliaries = {
        "sv": {"har": "har", "hade": "hadde"},
        "da": {"har": "har", "havde": "hadde"},
        "nb": {"har": "har", "hadde": "hadde"},
    }
    copulas = {
        "sv": {"är": "er", "var": "var", "blir": "blir", "blev": "ble"},
        "da": {"er": "er", "var": "var", "bliver": "blir", "blev": "ble"},
        "nb": {"er": "er", "var": "var", "blir": "blir", "ble": "ble"},
    }
    time_phrases = build_time_phrases(entries, cid_to_idx)

    payload = {
        "schema": SCHEMA,
        "source_repo": "https://github.com/0cwa/universal-skandinavian",
        "source_commit": source_commit,
        "source_dictionary_sha256": sha256_bytes(dict_gz.read_bytes()),
        "evidence_class": "model_proposed",
        "aliases": aliases,
        "stats": {"concepts": len(concepts), **stats},
        "grammar": {
            "modals": modals,
            "auxiliaries": auxiliaries,
            "copulas": copulas,
            "time_phrases": time_phrases,
            "negation": {"sv": ["inte", "ej"], "da": ["ikke"], "nb": ["ikke"]},
            "subordinators": {"sv": {"att": "at", "om": "hvis", "när": "når", "eftersom": "eftersom", "som": "som"},
                              "da": {"at": "at", "hvis": "hvis", "når": "når", "fordi": "eftersom", "eftersom": "eftersom", "som": "som"},
                              "nb": {"at": "at", "hvis": "hvis", "når": "når", "fordi": "eftersom", "ettersom": "eftersom", "som": "som"}},
            "wh_words": {"sv": {"vem": "hvem", "vad": "hvad", "var": "hvor", "när": "når", "hur": "hvordan", "varför": "hvorfor"},
                         "da": {"hvem": "hvem", "hvad": "hvad", "hvor": "hvor", "hvornår": "når", "hvordan": "hvordan", "hvorfor": "hvorfor"},
                         "nb": {"hvem": "hvem", "hva": "hvad", "hvor": "hvor", "når": "når", "hvordan": "hvordan", "hvorfor": "hvorfor"}},
        },
        "concepts": concepts,
        "maps": final_maps,
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    OUT.write_bytes(raw)
    return {
        "path": OUT.relative_to(ROOT).as_posix(),
        "bytes": len(raw),
        "sha256": sha256_bytes(raw),
        "stats": payload["stats"],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uscan-dir", type=Path, default=DEFAULT_USCAN)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args(argv)
    print(json.dumps(export(args.uscan_dir.resolve(), args.source_commit), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
