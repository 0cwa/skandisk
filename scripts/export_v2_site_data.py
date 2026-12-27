#!/usr/bin/env python3
"""Export the verified Skandisk v2 release dictionary into learner-site assets.

Reads a built universal-skandinavian/v2/release directory (verifying that the
independent audit passed with zero stale rows) and writes deterministic public
site data and download files under learner-site/.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RELEASE = ROOT.parent / "universal-skandinavian" / "v2" / "release"
SITE = ROOT / "learner-site"
DATA_OUT = SITE / "data" / "v2-dictionary.json"
DOWNLOADS_DIR = SITE / "downloads" / "v2"

SCHEMA = "skandisk_v2_site_dictionary_v1"
TSV_HEADER = [
    "rank", "id", "band", "pos", "meaning_en", "primary_form", "a_o_spelling",
    "accepted_forms", "ipa", "speaker_variants", "label", "sv", "da", "nb",
    "conflict_audiences",
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compact_conflict(conflict: dict) -> dict:
    return {
        "k": conflict.get("kind", ""),
        "s": conflict.get("severity", ""),
        "t": conflict.get("trigger_form", ""),
        "sc": conflict.get("scope", ""),
        "nw": conflict.get("native_word", ""),
        "ng": conflict.get("native_gloss", ""),
        "a": conflict.get("audiences", {}),
    }


def compact_witness(row: dict) -> str | dict:
    """Compact a sense_evidence witness row while preserving COR/partial/example metadata."""
    word = row["word"]
    sense_id = row.get("sense_id") or ""
    partial = bool(row.get("partial"))
    examples = list(row.get("usage_examples") or ())
    is_cor = sense_id.startswith("COR.")
    if partial or examples or is_cor:
        out: dict[str, object] = {"w": word, "id": sense_id}
        if partial:
            out["pt"] = True
        if examples:
            out["ex"] = examples
        if is_cor:
            out["cor"] = True
        return out
    return f"{word} ({sense_id})" if sense_id else word


def compact_entry(entry: dict) -> dict:
    forms = []
    for af in entry["accepted_forms"]:
        item = {
            "f": af["form"],
            "ipa": af["project_ipa"],
            "cl": af["morphology"]["class"],
            "sl": af["morphology"]["slots"],
        }
        a_o = af["orthographies"]["a_o"]
        if a_o != af["form"]:
            item["o"] = a_o
        if af.get("speaker_variants"):
            item["sv"] = af["speaker_variants"]
        forms.append(item)
    out = {
        "id": entry["id"],
        "r": entry["release_rank"],
        "b": entry["band"],
        "p": entry["pos"],
        "m": entry["meaning_en"],
        "f": entry["primary_form"],
        "l": entry["label"],
        "af": forms,
        "ne": entry["native_equivalents"],
        "se": {
            lang: [compact_witness(row) for row in rows]
            for lang, rows in entry["sense_evidence"].items()
        },
    }
    a_o = entry["orthographies"]["a_o"]
    if a_o != entry["primary_form"]:
        out["o"] = a_o
    if entry.get("aliases"):
        out["al"] = list(entry["aliases"])
    if entry.get("conflicts"):
        out["cf"] = [compact_conflict(c) for c in entry["conflicts"]]
    return out


def build_tsv(entries: list[dict]) -> bytes:
    lines = ["\t".join(TSV_HEADER)]
    for e in entries:
        af0 = e["accepted_forms"][0]
        accepted = ", ".join(f["form"] for f in e["accepted_forms"])
        variants = ", ".join(af0.get("speaker_variants") or ())
        audiences = sorted({aud for c in e.get("conflicts", ()) for aud in c.get("audiences", ())})
        row = [
            str(e["release_rank"]),
            e["id"],
            str(e["band"]),
            e["pos"],
            e["meaning_en"],
            e["primary_form"],
            e["orthographies"]["a_o"],
            accepted,
            af0["project_ipa"],
            variants,
            e["label"],
            ", ".join(e["native_equivalents"].get("sv", ())),
            ", ".join(e["native_equivalents"].get("da", ())),
            ", ".join(e["native_equivalents"].get("nb", ())),
            ",".join(audiences),
        ]
        lines.append("\t".join(cell.replace("\t", " ").replace("\n", " ") for cell in row))
    return ("\n".join(lines) + "\n").encode("utf-8")


def export(release_dir: Path, source_commit: str) -> dict:
    dict_gz = release_dir / "dictionary.jsonl.gz"
    conflicts_path = release_dir / "conflicts.json"
    summary_path = release_dir / "summary.json"
    for p in (dict_gz, conflicts_path, summary_path):
        if not p.is_file():
            raise FileNotFoundError(f"Missing v2 release artifact: {p}")

    summary = json.loads(summary_path.read_text("utf-8"))
    audit = summary.get("audit") or {}
    if not audit.get("independent") or not audit.get("passed") or audit.get("stale_rows"):
        raise ValueError(f"Refusing to publish v2 release without a passing clean independent audit: {audit}")

    entries = [
        json.loads(line)
        for line in gzip.decompress(dict_gz.read_bytes()).decode("utf-8").splitlines()
        if line.strip()
    ]
    if len(entries) != summary["concepts"]:
        raise ValueError(f"Entry count mismatch: {len(entries)} vs {summary['concepts']}")

    compact = [compact_entry(e) for e in entries]
    aliases = {
        alias_id: e["id"]
        for e in entries
        for alias_id in (e.get("aliases") or ())
    }
    audit_details = None
    release_audit_path = release_dir.parent / "data" / "release_audit.json"
    if release_audit_path.is_file():
        raw = json.loads(release_audit_path.read_text("utf-8"))
        if raw.get("round") == audit.get("round"):
            is_recheck = (
                bool(raw.get("recheck"))
                or ("recheck" in str(raw.get("auditor", "")).lower())
                or ("recheck" in str(audit.get("auditor", "")).lower())
                or bool(audit.get("initial_review"))
                or bool(audit.get("previous_rechecks"))
            )
            audit_details = {
                "recheck": is_recheck,
                "borderline_count": len(raw.get("borderline_not_counted", ())),
                "method": raw.get("method", ""),
            }

    site_payload = {
        "schema": SCHEMA,
        "source_repo": "https://github.com/0cwa/universal-skandinavian",
        "source_commit": source_commit,
        "source_dictionary_sha256": sha256_bytes(dict_gz.read_bytes()),
        "source_concept_ids": len(entries) + len(aliases),
        "aliases": aliases,
        **({"audit_details": audit_details} if audit_details is not None else {}),
        "summary": {
            "concepts": summary["concepts"],
            "accepted_forms": summary["accepted_forms"],
            "concepts_with_several_forms": summary["concepts_with_several_forms"],
            "labels": summary["labels"],
            "morphology": summary["morphology"],
            "ipa": {k: summary["ipa"][k] for k in ("forms", "null", "outside_inventory")},
            "coverage": summary["coverage"],
            "conflicts": summary["conflicts"],
            "audit": audit,
            "evidence": summary["evidence"],
        },
        "entries": compact,
    }

    DATA_OUT.parent.mkdir(parents=True, exist_ok=True)
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

    json_bytes = (json.dumps(site_payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    DATA_OUT.write_bytes(json_bytes)

    tsv_bytes = build_tsv(entries)
    (DOWNLOADS_DIR / "skandisk-v2-dictionary.tsv").write_bytes(tsv_bytes)
    shutil.copyfile(dict_gz, DOWNLOADS_DIR / "skandisk-v2-dictionary.jsonl.gz")
    shutil.copyfile(conflicts_path, DOWNLOADS_DIR / "skandisk-v2-conflicts.json")
    shutil.copyfile(summary_path, DOWNLOADS_DIR / "skandisk-v2-summary.json")

    outputs = [
        DATA_OUT,
        DOWNLOADS_DIR / "skandisk-v2-dictionary.tsv",
        DOWNLOADS_DIR / "skandisk-v2-dictionary.jsonl.gz",
        DOWNLOADS_DIR / "skandisk-v2-conflicts.json",
        DOWNLOADS_DIR / "skandisk-v2-summary.json",
    ]
    return {
        (p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else p.as_posix()): {
            "bytes": p.stat().st_size,
            "sha256": sha256_bytes(p.read_bytes()),
        }
        for p in outputs
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-dir", type=Path, default=DEFAULT_RELEASE)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args(argv)
    result = export(args.release_dir.resolve(), args.source_commit)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
