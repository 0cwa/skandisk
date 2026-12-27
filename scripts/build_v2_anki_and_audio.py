#!/usr/bin/env python3
"""Build the Skandisk v2 Anki deck (.apkg) and Piper TTS MP3 audio for all concepts.

Synthesizes citation-word audio from the exact v2 IPA field using Piper's raw-IPA
block (`[[ <ipa> ]]`) with the pinned Norwegian Talesyntese medium voice, encodes
each clip to compact mono MP3, and packages all concepts into a deterministic
Anki 2.1 `.apkg` archive plus a manifest and README under `learner-site/downloads/v2/`.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from html import escape
import io
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import wave
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "learner-site"
V2_DICT = SITE / "data" / "v2-dictionary.json"
V2_DOWNLOADS = SITE / "downloads" / "v2"

VOICE_REPOSITORY = "https://huggingface.co/rhasspy/piper-voices"
VOICE_REVISION = "6b9cfaacb4fb2e02a9621227e3c1a48bec9710c3"
MODEL_SHA256 = "f5f33d4e2a67cbef7cc5bab6d4b773a815e6a5cb02438509ea9b7493696f539f"
CONFIG_SHA256 = "48a75caac2cd2515e85aa4bc3fbf6c2c5f3b663b811291ca0a71628a51b05865"
MODEL_CARD_SHA256 = "d728ecea4943d315ee7e4cd5de00f425a40b79c691e01f72062f4c9ebaaa8bb6"

ANKI_EPOCH = 1798243200  # 2026-12-26T00:00:00Z
NOTE_UPDATED = 1798336800  # 2026-12-27T02:00:00Z (v2.2 content revision for imports into an existing collection)
MODEL_ID = 1798243201
DECK_ID = 1798243202
FIXED_ZIP_TIME = (2026, 12, 26, 0, 0, 0)

POS_NAMES = {
    "N": "Noun", "V": "Verb", "A": "Adjective", "ADV": "Adverb",
    "PREP": "Preposition", "CONJ": "Conjunction", "PD": "Pronoun / determiner",
    "NUM": "Numeral", "INTJ": "Interjection",
}
AUDIENCE_NAMES = {"en": "English", "da": "Danish", "sv": "Swedish", "no": "Norwegian"}
SLOT_LABELS = {
    "base": "Base", "sg_ind": "Sg. indef.", "sg_def": "Sg. def.",
    "pl_ind": "Pl. indef.", "pl_def": "Pl. def.",
    "gen_sg_ind": "Gen. sg. indef.", "gen_sg_def": "Gen. sg. def.",
    "gen_pl_ind": "Gen. pl. indef.", "gen_pl_def": "Gen. pl. def.",
    "infinitive": "Infinitive", "present": "Present", "past": "Past",
    "supine": "Supine", "imperative": "Imperative",
    "present_participle": "Pres. part.", "past_participle": "Past part.",
    "passive_infinitive": "Pass. inf.", "passive_present": "Pass. pres.",
    "common": "Common", "neuter": "Neuter", "plural": "Plural",
    "definite": "Definite", "comparative": "Comparative", "superlative": "Superlative",
    "subject": "Subject", "object": "Object",
    "possessive_common": "Poss. (c)", "possessive_neuter": "Poss. (n)",
    "possessive_plural": "Poss. (pl)",
}

FIELDS = [
    "ConceptId", "Rank", "Band", "PrimaryForm", "AltOrthoForm", "AcceptedForms",
    "PartOfSpeech", "Label", "MeaningEn", "IPA", "SpeakerVariants", "Audio",
    "Inflections", "NativeEquivalents", "SourceSenses", "Conflicts",
]

CARD_CSS = """
.card {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  font-size: 16px;
  line-height: 1.5;
  color: #172321;
  background: #f9faf8;
  text-align: left;
  padding: 16px;
  max-width: 640px;
  margin: 0 auto;
}
.nightMode .card { color: #ecf2f0; background: #141b1a; }
.meta { font-size: 12px; color: #4c635f; text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 6px; }
.nightMode .meta { color: #9cb5b0; }
.word { font-size: 32px; font-weight: 700; color: #193d37; margin: 4px 0; }
.nightMode .word { color: #8ad4c3; }
.alt-ortho { font-size: 16px; color: #4c635f; margin-bottom: 6px; }
.accepted { font-size: 14px; color: #3d524e; margin-bottom: 10px; }
.ipa { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 15px; color: #1f4f46; }
.nightMode .ipa { color: #a7dfd2; }
.meaning { font-size: 20px; font-weight: 600; margin: 10px 0 8px; }
.section { margin-top: 12px; padding-top: 10px; border-top: 1px solid #d5dfdc; font-size: 14px; }
.nightMode .section { border-top-color: #2c3c39; }
.section h4 { margin: 0 0 6px; font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; color: #4c635f; }
.nightMode .section h4 { color: #9cb5b0; }
.grid { display: grid; grid-template-columns: auto 1fr; gap: 3px 12px; }
.grid dt { font-weight: 600; color: #4c635f; }
.grid dd { margin: 0; }
.morph-note { font-size: 12px; color: #4c635f; margin-bottom: 4px; }
.nightMode .morph-note { color: #9cb5b0; }
.conflict { background: #fff6e5; border-left: 3px solid #b86e00; padding: 6px 10px; margin: 6px 0; border-radius: 4px; font-size: 13px; }
.nightMode .conflict { background: #2d2415; border-left-color: #e29b29; }
.caveat { margin-top: 14px; font-size: 11px; color: #5f726e; }
"""

FRONT_TMPL = """
<div class="meta">Skandisk v2 · #{{Rank}} · Band {{Band}} · {{PartOfSpeech}} · {{Label}}</div>
<div class="word" lang="x-skandisk">{{PrimaryForm}}</div>
{{#AltOrthoForm}}<div class="alt-ortho">å ä ö: {{AltOrthoForm}}</div>{{/AltOrthoForm}}
{{#AcceptedForms}}<div class="accepted">Also accepted: {{AcceptedForms}}</div>{{/AcceptedForms}}
<div class="audio">{{Audio}}</div>
"""

BACK_TMPL = """
{{FrontSide}}
<hr id="answer">
<div class="meaning">{{MeaningEn}}</div>
<div class="ipa">/{{IPA}}/{{#SpeakerVariants}} · variants: [{{SpeakerVariants}}]{{/SpeakerVariants}}</div>
{{#Inflections}}<div class="section"><h4>Inflections</h4>{{Inflections}}</div>{{/Inflections}}
{{#NativeEquivalents}}<div class="section"><h4>Swedish · Danish · Norwegian</h4>{{NativeEquivalents}}</div>{{/NativeEquivalents}}
{{#Conflicts}}<div class="section"><h4>False friends &amp; speaker notes</h4>{{Conflicts}}</div>{{/Conflicts}}
{{#SourceSenses}}<div class="section"><h4>Source senses ({{ConceptId}})</h4>{{SourceSenses}}</div>{{/SourceSenses}}
<div class="caveat">Skandisk v2 draft (model-proposed senses, rule-derived inflections, synthetic Piper Norwegian-voice IPA audio; not yet validated by native listeners).</div>
"""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def field_checksum(first_field: str) -> int:
    return int(hashlib.sha1(first_field.encode("utf-8")).hexdigest()[:8], 16)


def render_wav_bytes(voice, ipa_clean: str) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        voice.synthesize_wav(f"[[ {ipa_clean} ]]", wf)
    return buf.getvalue()


def wav_to_mp3(wav_bytes: bytes) -> bytes:
    proc = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-f", "wav", "-i", "pipe:0",
            "-codec:a", "libmp3lame", "-b:a", "32k", "-ar", "22050", "-ac", "1",
            "-write_xing", "0", "-id3v2_version", "0", "-f", "mp3", "pipe:1",
        ],
        input=wav_bytes,
        capture_output=True,
        check=True,
    )
    if not proc.stdout:
        raise ValueError("ffmpeg produced empty MP3 output")
    return proc.stdout


def format_inflections(entry: dict) -> str:
    blocks = []
    for af in entry["af"]:
        slots = af.get("sl") or {}
        if not slots:
            continue
        cl = af.get("cl")
        morph_note = ""
        if cl == "singular_only":
            morph_note = "<div class=\"morph-note\">Singular only</div>"
        elif cl == "non_gradable":
            morph_note = "<div class=\"morph-note\">Positive forms only (non-gradable)</div>"
        rows = "".join(
            f"<dt>{escape(SLOT_LABELS.get(k, k.replace('_', ' ')))}</dt>"
            f"<dd lang=\"x-skandisk\">{escape(str(v))}</dd>"
            for k, v in slots.items()
        )
        ipa = af.get("ipa")
        ipa_html = f" <span class=\"ipa\">/{escape(str(ipa))}/</span>" if ipa else ""
        prefix = f"<div><strong>{escape(af['f'])}</strong>{ipa_html}</div>" if len(entry["af"]) > 1 else ""
        blocks.append(f"{prefix}{morph_note}<dl class=\"grid\">{rows}</dl>")
    return "".join(blocks)


def format_natives(entry: dict) -> str:
    ne = entry.get("ne") or {}
    parts = []
    for code, label in (("sv", "SV"), ("da", "DA"), ("nb", "NO")):
        vals = ne.get(code) or []
        parts.append(f"<dt>{label}</dt><dd>{escape(', '.join(vals) or '—')}</dd>")
    return f"<dl class=\"grid\">{''.join(parts)}</dl>"


def format_witness(item: str | dict) -> str:
    if isinstance(item, str):
        match = re.match(r"^(.*?) \((COR\.[^)]+)\)$", item)
        if match:
            return f"{escape(match.group(1))} ({escape(match.group(2))} · COR lemma reference)"
        return escape(item)
    word = escape(str(item.get("w") or ""))
    sense_id = str(item.get("id") or "")
    notes = []
    if item.get("cor") or sense_id.startswith("COR."):
        notes.append("COR lemma reference")
    if item.get("pt"):
        notes.append("partial")
    if item.get("ex"):
        notes.append("usage examples: " + ", ".join(str(x) for x in item["ex"]))
    meta_parts = ([escape(sense_id)] if sense_id else []) + [escape(n) for n in notes]
    return f"{word} ({' · '.join(meta_parts)})" if meta_parts else word


def format_senses(entry: dict) -> str:
    se = entry.get("se") or {}
    parts = []
    for code, label in (("sv", "SV"), ("da", "DA"), ("nb", "NO")):
        vals = [format_witness(item) for item in (se.get(code) or [])]
        parts.append(f"<span><strong>{label}:</strong> {', '.join(vals) or '—'}</span>")
    return " · ".join(parts)


def format_conflicts(entry: dict) -> str:
    conflicts = entry.get("cf") or []
    if not conflicts:
        return ""
    cards = []
    for c in conflicts:
        meta = f"{c.get('k', '').replace('_', ' ')} ({c.get('s', 'note')})"
        if c.get("t"):
            meta += f" · “{c['t']}”"
        lines = [f"<div><strong>{escape(meta)}</strong></div>"]
        audiences = c.get("a") or {}
        for code in ("en", "da", "sv", "no"):
            if code in audiences and audiences[code]:
                lines.append(f"<div><strong>{AUDIENCE_NAMES[code]}:</strong> {escape(audiences[code])}</div>")
        cards.append(f"<div class=\"conflict\">{''.join(lines)}</div>")
    return "".join(cards)


def build_apkg(entries: list[dict], audio_map: dict[str, tuple[str, bytes]], destination: Path) -> dict:
    """Create a deterministic Anki 2.1 `.apkg` archive."""
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE col (
            id integer primary key, crt integer not null, mod integer not null,
            scm integer not null, ver integer not null, dty integer not null,
            usn integer not null, ls integer not null, conf text not null,
            models text not null, decks text not null, dconf text not null,
            tags text not null
        );
        CREATE TABLE notes (
            id integer primary key, guid text not null, mid integer not null,
            mod integer not null, usn integer not null, tags text not null,
            flds text not null, sfld integer not null, csum integer not null,
            flags integer not null, data text not null
        );
        CREATE TABLE cards (
            id integer primary key, nid integer not null, did integer not null,
            ord integer not null, mod integer not null, usn integer not null,
            type integer not null, queue integer not null, due integer not null,
            ivl integer not null, factor integer not null, reps integer not null,
            lapses integer not null, left integer not null, odue integer not null,
            odid integer not null, flags integer not null, data text not null
        );
        CREATE TABLE revlog (
            id integer primary key, cid integer not null, usn integer not null,
            ease integer not null, ivl integer not null, lastIvl integer not null,
            factor integer not null, time integer not null, type integer not null
        );
        CREATE TABLE graves (usn integer not null, oid integer not null, type integer not null);
        CREATE INDEX ix_notes_usn on notes (usn);
        CREATE INDEX ix_cards_usn on cards (usn);
        CREATE INDEX ix_revlog_usn on revlog (usn);
        CREATE INDEX ix_cards_nid on cards (nid);
        CREATE INDEX ix_cards_sched on cards (did, queue, due);
        CREATE INDEX ix_revlog_cid on revlog (cid);
        CREATE INDEX ix_notes_csum on notes (csum);
    """)

    model = {
        str(MODEL_ID): {
            "id": MODEL_ID,
            "name": "Skandisk v2 Vocabulary",
            "type": 0,
            "mod": ANKI_EPOCH,
            "usn": -1,
            "sortf": 3,
            "did": DECK_ID,
            "tmpls": [{
                "name": "Recognition",
                "ord": 0,
                "qfmt": FRONT_TMPL.strip(),
                "afmt": BACK_TMPL.strip(),
                "bqfmt": "",
                "bafmt": "",
                "did": None,
                "bfont": "",
                "bsize": 0,
            }],
            "flds": [
                {"name": name, "ord": idx, "sticky": False, "rtl": False,
                 "font": "Arial", "size": 20, "media": []}
                for idx, name in enumerate(FIELDS)
            ],
            "css": CARD_CSS.strip(),
            "latexPre": "",
            "latexPost": "",
            "latexsvg": False,
            "req": [[0, "all", [3]]],
            "tags": [],
            "vers": [],
        }
    }
    decks = {
        "1": {
            "id": 1, "name": "Default", "mod": ANKI_EPOCH, "usn": -1,
            "lrnToday": [0, 0], "revToday": [0, 0], "newToday": [0, 0],
            "timeToday": [0, 0], "collapsed": False, "desc": "", "dyn": 0,
            "conf": 1, "extendNew": 10, "extendRev": 50,
        },
        str(DECK_ID): {
            "id": DECK_ID,
            # Anki matches decks by name on import. Renaming would put new cards in a second deck.
            "name": "Skandisk v2 (3,225 concepts)",
            "mod": ANKI_EPOCH,
            "usn": -1,
            "lrnToday": [0, 0], "revToday": [0, 0], "newToday": [0, 0],
            "timeToday": [0, 0], "collapsed": False,
            "desc": f"Skandisk v2 release dictionary ({len(entries):,} concepts, full inflections, Norwegian-anchored clear IPA, synthetic Piper audio, å æ ø / å ä ö support, and en/da/sv/no false-friend notes). Model-proposed draft.",
            "dyn": 0, "conf": 1, "extendNew": 10, "extendRev": 50,
        },
    }
    conf = {
        "activeDecks": [1], "curDeck": 1, "newSpread": 0, "collapseTime": 1200,
        "timeLim": 0, "estTimes": True, "dueCounts": True, "curModel": MODEL_ID,
        "nextPos": len(entries) + 1, "sortType": "noteFld", "sortBackwards": False,
        "addToCur": True,
    }
    dconf = {
        "1": {
            "id": 1, "name": "Default", "replayq": True,
            "lapse": {"leechFails": 8, "minInt": 1, "delays": [10], "leechAction": 0, "mult": 0},
            "rev": {"perDay": 200, "ivlFct": 1, "maxIvl": 36500, "minSpace": 1, "ease4": 1.3, "fuzz": 0.05, "bury": False},
            "timer": 0, "maxTaken": 60, "usn": 0,
            "new": {"perDay": 20, "delays": [1, 10], "separate": True, "ints": [1, 4, 7], "initialFactor": 2500, "bury": False, "order": 1},
            "mod": 0, "autoplay": True,
        }
    }
    conn.execute(
        "INSERT INTO col VALUES (1, ?, ?, ?, 11, 0, 0, 0, ?, ?, ?, ?, '{}')",
        (
            ANKI_EPOCH, ANKI_EPOCH * 1000, ANKI_EPOCH * 1000,
            json.dumps(conf, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            json.dumps(model, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            json.dumps(decks, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            json.dumps(dconf, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        ),
    )

    for idx, entry in enumerate(entries, start=1):
        cid = entry["id"]
        af0 = entry["af"][0]
        alts = ", ".join(af["f"] for af in entry["af"][1:])
        variants = ", ".join(af0.get("sv") or ())
        filename, _ = audio_map[cid]
        pos_name = POS_NAMES.get(entry["p"], entry["p"])
        field_values = [
            cid,
            str(entry["r"]),
            str(entry["b"]),
            entry["f"],
            entry.get("o", ""),
            alts,
            pos_name,
            entry["l"],
            entry["m"],
            af0["ipa"],
            variants,
            f"[sound:{filename}]",
            format_inflections(entry),
            format_natives(entry),
            format_senses(entry),
            format_conflicts(entry),
        ]
        flds = "\x1f".join(field_values)
        sfld = entry["f"]
        guid = f"skandisk-v2-{cid}"
        note_id = ANKI_EPOCH * 1000 + idx
        card_id = ANKI_EPOCH * 1000 + 100_000 + idx
        tags = f" skandisk-v2 band-{entry['b']} pos-{entry['p'].lower()} status-{entry['l'].replace(':', '-')} "
        conn.execute(
            "INSERT INTO notes VALUES (?, ?, ?, ?, -1, ?, ?, ?, ?, 0, '')",
            (note_id, guid, MODEL_ID, NOTE_UPDATED, tags, flds, sfld, field_checksum(field_values[0])),
        )
        conn.execute(
            "INSERT INTO cards VALUES (?, ?, ?, 0, ?, -1, 0, 0, ?, 0, 0, 0, 0, 0, 0, 0, 0, '')",
            (card_id, note_id, DECK_ID, ANKI_EPOCH, idx),
        )

    integrity = conn.execute("PRAGMA integrity_check").fetchone()
    if integrity != ("ok",):
        conn.close()
        raise ValueError(f"SQLite integrity check failed: {integrity}")
    db_bytes = conn.serialize()
    conn.close()

    ordered_media = sorted(audio_map.values(), key=lambda item: item[0])
    media_json_map = {str(i): fname for i, (fname, _) in enumerate(ordered_media)}
    media_json_bytes = json.dumps(media_json_map, ensure_ascii=True, separators=(",", ":")).encode("utf-8")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        def add_member(name: str, payload: bytes, compress: int = zipfile.ZIP_DEFLATED) -> None:
            info = zipfile.ZipInfo(name, date_time=FIXED_ZIP_TIME)
            info.compress_type = compress
            info.external_attr = 0o644 << 16
            zf.writestr(info, payload)

        add_member("collection.anki2", db_bytes)
        add_member("media", media_json_bytes)
        for i, (_, mp3_bytes) in enumerate(ordered_media):
            add_member(str(i), mp3_bytes, compress=zipfile.ZIP_STORED)

    return {
        "apkg_bytes": destination.stat().st_size,
        "apkg_sha256": sha256_bytes(destination.read_bytes()),
        "db_sha256": sha256_bytes(db_bytes),
        "notes": len(entries),
        "media_files": len(ordered_media),
    }


def _ordinal(n: int) -> str:
    if 10 <= (n % 100) <= 20:
        return f"{n}th"
    return f"{n}{({1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th'))}"


def _step_rate(step: dict) -> float:
    rate = step.get("error_rate")
    if rate is not None:
        return float(rate)
    rows = step.get("rows") or 0
    return (step["error_rows"] / rows) if rows else 0.0


def normalize_previous_rechecks(audit: dict) -> list[dict]:
    """Return prior same-sample recheck steps earliest-to-latest, honoring legacy first_recheck_error_rows."""
    raw_prev = audit.get("previous_rechecks")
    if raw_prev is not None:
        return [
            {
                "rows": item["rows"],
                "error_rows": item["error_rows"],
                "error_rate": _step_rate(item),
                "passed": item.get("passed"),
            }
            for item in raw_prev
            if isinstance(item, dict) and "error_rows" in item and "rows" in item
        ]
    init = audit.get("initial_review") or {}
    if "first_recheck_error_rows" in init and "rows" in init:
        rows = init["rows"]
        err = init["first_recheck_error_rows"]
        return [{
            "rows": rows,
            "error_rows": err,
            "error_rate": (err / rows) if rows else 0.0,
            "passed": False,
        }]
    return []


def write_readme(
    path: Path,
    summary: dict,
    apkg_info: dict,
    audio_bytes_total: int,
    *,
    aliases: dict[str, str] | None = None,
    canonical_forms: dict[str, str] | None = None,
    audit_details: dict | None = None,
) -> None:
    audit = summary["audit"]
    round_num = audit["round"]
    auditor = audit.get("auditor", "independent reviewer")
    if audit_details is not None and "recheck" in audit_details:
        is_recheck = bool(audit_details["recheck"])
    else:
        is_recheck = (
            ("recheck" in str(auditor).lower())
            or bool(audit.get("initial_review"))
            or bool(audit.get("previous_rechecks"))
        )

    audit_kind = "independent blind recheck" if is_recheck else "independent blind review"
    alias_count = len(aliases or {})
    source_concepts = summary["concepts"] + alias_count
    alias_note = (
        f" (covering {source_concepts:,} source concept IDs via {alias_count:,} merged aliases)"
        if alias_count
        else ""
    )

    if is_recheck:
        init = audit.get("initial_review") or {}
        prev_rechecks = normalize_previous_rechecks(audit)
        parts = []
        seq_steps = []
        if init and "error_rows" in init and "rows" in init:
            init_rate = _step_rate(init)
            parts.append(
                f"The initial Round {round_num} review flagged {init['error_rows']} of {init['rows']} rows "
                f"({init_rate:.1%})."
            )
            seq_steps.append(f"{init['error_rows']}/{init['rows']} = {init_rate:.1%}")
        for idx, rec in enumerate(prev_rechecks, start=1):
            rec_rate = _step_rate(rec)
            parts.append(
                f"The {_ordinal(idx)} recheck found {rec['error_rows']} of {rec['rows']} rows ({rec_rate:.1%})."
            )
            seq_steps.append(f"{rec['error_rows']}/{rec['rows']} = {rec_rate:.1%}")
        criteria = ", ".join(f"{k}: {v}" for k, v in (audit.get("errors_by_criterion") or {}).items())
        final_rate = _step_rate(audit)
        seq_steps.append(f"{audit['error_rows']}/{audit['rows']} = {final_rate:.1%}")
        borderline = (audit_details or {}).get("borderline_count")
        borderline_note = (
            f" {borderline} borderline observations were logged separately without counting as errors."
            if borderline
            else ""
        )
        parts.append(
            f"The final Round {round_num} independent blind recheck ({auditor}) found "
            f"{audit['error_rows']} of {audit['rows']} rows ({final_rate:.1%}) "
            f"against a {audit.get('limit', 0.05):.0%} limit."
            + (f" Errors by criterion: {criteria}." if criteria else "")
            + borderline_note
        )
        if len(seq_steps) > 1:
            parts.append(f"Same-sample sequence: {' -> '.join(seq_steps)}.")
        parts.append(
            "All checks in this sequence used the same sample after corrections (each recheck by a separate "
            "model reviewer who had not seen the previous findings) and measure residual issues in that sample only, "
            "not fresh validation."
        )
        audit_para = " ".join(parts)
    else:
        criteria = ", ".join(f"{k}: {v}" for k, v in (audit.get("errors_by_criterion") or {}).items())
        borderline = (audit_details or {}).get("borderline_count")
        borderline_note = (
            f" {borderline} borderline notes were logged separately without counting as errors."
            if borderline
            else ""
        )
        audit_para = (
            f"Round {round_num} fresh independent blind review ({auditor}) found "
            f"{audit['error_rows']} of {audit['rows']} rows ({audit['error_rate']:.1%}) "
            f"against a {audit.get('limit', 0.05):.0%} limit."
            + (f" Errors by criterion: {criteria}." if criteria else "")
            + borderline_note
        )

    upgrade_section = ""
    if aliases:
        sorted_aliases = sorted(aliases.items())
        browse_query = f"-is:suspended ({' OR '.join(f'ConceptId:{aid}' for aid, _ in sorted_aliases)})"
        mapping_lines = "\n".join(
            f"  {old_id} -> {canon_id} ({canonical_forms[canon_id]})"
            if canonical_forms and canon_id in canonical_forms
            else f"  {old_id} -> {canon_id}"
            for old_id, canon_id in sorted_aliases
        )
        upgrade_section = f"""
Upgrading from an earlier v2 deck (optional alias note suspension):
- Before upgrading, back up your Anki collection or export any personal edits that predate
  this deck revision so nothing you customized earlier is overwritten unexpectedly.
- Importing skandisk-v2.apkg with Anki's default "Update notes: if newer" setting updates
  canonical notes whose deck revision is newer while keeping your review history and preserving
  any private edits you made more recently in your collection.
- The {alias_count:,} retired duplicate alias notes remain in your collection so no learner
  history is deleted.
- To find and optionally suspend (rather than delete) unsuspended retired alias notes in Anki:
  1. Open Browse in Anki.
  2. Paste the search query below into the search box and press Enter (the -is:suspended filter
     excludes already-suspended notes so repeating this step cannot unsuspend them):
     {browse_query}
  3. Select all matching notes and press Ctrl+J (Toggle Suspend).
- Retired alias -> canonical concept map:
{mapping_lines}
"""

    text = f"""Skandisk v2 — Dictionary, Anki Deck & Synthetic Audio Package
==============================================================

Contents of learner-site/downloads/v2/:
- skandisk-v2.apkg                 Anki 2.1 deck ({apkg_info['notes']} concepts, {apkg_info['media_files']} embedded Piper MP3 clips)
- skandisk-v2-dictionary.tsv       UTF-8 tab-separated wordlist ({summary['concepts']} concepts){alias_note}
- skandisk-v2-dictionary.jsonl.gz  Full structured v2 release (inflections, IPA, sense IDs, conflicts)
- skandisk-v2-conflicts.json       Per-language false-friend & homograph index (en, da, sv, no)
- skandisk-v2-summary.json         Build metrics and passing Round {round_num} {audit_kind} ({audit['error_rows']}/{audit['rows']} = {audit['error_rate']:.1%})
- skandisk-v2-audio-manifest.json  SHA-256 manifest for all {apkg_info['media_files']} Piper TTS MP3 clips ({audio_bytes_total:,} bytes total)

{audit_para}

How to import into Anki:
1. Install Anki (https://apps.ankiweb.net/).
2. Choose File -> Import and select skandisk-v2.apkg.
3. Cards are ordered by everyday frequency rank (#1 to #{summary['concepts']}).
   Each note uses a stable concept GUID (`skandisk-v2-<concept_id>`) so future v2.x updates
   can refresh card content without losing your review history.
4. The deck keeps its original name, Skandisk v2 (3,225 concepts), so updates add cards
   to the same deck. This package contains {apkg_info['notes']:,} notes{alias_note}.
{upgrade_section}
What each Anki card includes:
- Primary Skandisk form (å æ ø), automatic å ä ö equivalent when different, and accepted alternatives
- Synthetic citation-word audio rendered from the exact v2 IPA (no spelling-to-sound guessing)
- Norwegian-anchored clear IPA plus accepted Swedish/Danish/Norwegian speaker variants
- Class-appropriate inflection paradigm (0 empty cells; singular-only nouns and non-gradable adjectives omit inapplicable slots)
- Swedish (SALDO), Danish (DanNet/COR), and Norwegian Bokmål (UiB) equivalents and sense IDs
- False-friend and homograph warnings tailored to English, Danish, Swedish, and Norwegian speakers

Important caveats:
- Meanings, forms, inflections, and IPA are `model_proposed` drafts backed by source dictionaries
  and automated rules; they have not yet been validated by native listeners.
- Audio clips are synthetic Piper 1.8.0 TTS renderings (`no_NO-talesyntese-medium`, revision
  `{VOICE_REVISION}`) driven directly from v2's IPA symbols. They are synthetic study drafts,
  not native recordings or phonetic verification.
"""
    path.write_text(text, encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v2-dict", type=Path, default=V2_DICT)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=V2_DOWNLOADS)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)

    model_bytes = args.model.read_bytes()
    config_bytes = args.config.read_bytes()
    model_card_path = args.model.parent / "MODEL_CARD"
    model_card_bytes = model_card_path.read_bytes()
    if sha256_bytes(model_bytes) != MODEL_SHA256:
        raise ValueError("Pinned Norwegian Talesyntese model SHA-256 mismatch")
    if sha256_bytes(config_bytes) != CONFIG_SHA256:
        raise ValueError("Pinned Norwegian Talesyntese config SHA-256 mismatch")
    if sha256_bytes(model_card_bytes) != MODEL_CARD_SHA256:
        raise ValueError("Pinned Norwegian Talesyntese MODEL_CARD SHA-256 mismatch")

    payload = json.loads(args.v2_dict.read_text("utf-8"))
    entries = payload["entries"]
    summary = payload["summary"]

    import onnxruntime
    from piper import PiperVoice

    onnxruntime.set_seed(20261226)
    voice = PiperVoice.load(args.model, args.config)

    cache_dir = args.cache_dir
    cache_dir.mkdir(parents=True, exist_ok=True)

    # First check phoneme validity across all entries before synthesizing.
    todo: list[tuple[str, str, Path]] = []
    audio_files: dict[str, tuple[str, bytes]] = {}
    for entry in entries:
        cid = entry["id"]
        ipa_raw = entry["af"][0]["ipa"]
        ipa_clean = ipa_raw.replace(".", "")
        groups = voice.phonemize(f"[[ {ipa_clean} ]]")
        missing = [s for grp in groups for s in grp if s not in voice.config.phoneme_id_map]
        if missing or not groups or not groups[0]:
            raise ValueError(f"Unmapped Piper phoneme(s) for {cid} ({ipa_raw}): {missing}")
        cache_key = sha256_bytes(f"{MODEL_SHA256}|{ipa_clean}".encode("utf-8"))[:16]
        cache_path = cache_dir / f"{cid}-{cache_key}.mp3"
        fname = f"skandisk-v2-{cid}.mp3"
        if cache_path.is_file() and cache_path.stat().st_size > 0:
            audio_files[cid] = (fname, cache_path.read_bytes())
        else:
            todo.append((cid, ipa_clean, cache_path))

    print(f"Total concepts: {len(entries)} | cached: {len(audio_files)} | to synthesize: {len(todo)}", flush=True)

    if todo:
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            pending = []
            for idx, (cid, ipa_clean, cache_path) in enumerate(todo, start=1):
                wav_bytes = render_wav_bytes(voice, ipa_clean)
                fut = pool.submit(wav_to_mp3, wav_bytes)
                pending.append((cid, cache_path, fut))
                if idx % 250 == 0 or idx == len(todo):
                    for p_cid, p_path, p_fut in pending:
                        mp3_bytes = p_fut.result()
                        p_path.write_bytes(mp3_bytes)
                        audio_files[p_cid] = (f"skandisk-v2-{p_cid}.mp3", mp3_bytes)
                    pending.clear()
                    print(f"Synthesized {idx}/{len(todo)} clips...", flush=True)

    if len(audio_files) != len(entries):
        raise ValueError(f"Audio count mismatch: {len(audio_files)} vs {len(entries)}")

    out_dir = args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    apkg_path = out_dir / "skandisk-v2.apkg"
    apkg_info = build_apkg(entries, audio_files, apkg_path)

    manifest_entries = []
    total_audio_bytes = 0
    for entry in entries:
        cid = entry["id"]
        fname, data = audio_files[cid]
        total_audio_bytes += len(data)
        manifest_entries.append({
            "id": cid,
            "form": entry["f"],
            "ipa": entry["af"][0]["ipa"],
            "file": fname,
            "bytes": len(data),
            "sha256": sha256_bytes(data),
        })

    audio_manifest = {
        "schema": "skandisk_v2_audio_manifest_v1",
        "scope": "word-level synthetic draft audio only; not native recordings or phonetic verification",
        "source_dictionary_sha256": payload["source_dictionary_sha256"],
        "voice": {
            "name": "Norwegian Talesyntese medium",
            "repository": VOICE_REPOSITORY,
            "revision": VOICE_REVISION,
            "model_sha256": MODEL_SHA256,
            "config_sha256": CONFIG_SHA256,
            "model_card_sha256": MODEL_CARD_SHA256,
            "input_mode": "Piper raw IPA block with syllable dots stripped",
            "format": "MP3 mono 22050 Hz 32 kbps",
        },
        "apkg": {
            "file": apkg_path.name,
            **apkg_info,
        },
        "counts": {
            "concepts": len(entries),
            "audio_clips": len(manifest_entries),
            "total_audio_bytes": total_audio_bytes,
        },
        "entries": manifest_entries,
    }
    manifest_path = out_dir / "skandisk-v2-audio-manifest.json"
    manifest_bytes = (json.dumps(audio_manifest, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)

    readme_path = out_dir / "README.txt"
    write_readme(
        readme_path,
        summary,
        apkg_info,
        total_audio_bytes,
        aliases=payload.get("aliases"),
        canonical_forms={e["id"]: e["f"] for e in entries},
        audit_details=payload.get("audit_details"),
    )

    print(json.dumps({
        "apkg": apkg_info,
        "manifest_sha256": sha256_bytes(manifest_bytes),
        "readme_sha256": sha256_bytes(readme_path.read_bytes()),
        "total_audio_bytes": total_audio_bytes,
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
