#!/usr/bin/env python3
"""Build a bounded, source-bound translation-candidate asset without raw data.

This consumes existing decisions; it does not choose new meanings or forms.
The ordered inputs are a starter core and two cumulative successor overlays,
not the complete current learner curriculum. Exact matches remain candidates:
neither one indexed sense nor successful replay disambiguates running text.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata

from uscan_translation_native_sv_da_v11 import (
    PACKET_PATH as SV_DA_PACKET, SCHEMA as SV_DA_SCHEMA,
    SOURCE_SPECS as SV_DA_SOURCES, build_packet as build_sv_da_packet,
    validate_packet as validate_sv_da_packet,
)

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "uscan_translation_bundle_0_1"
NATIVE_SCHEMA = "uscan_translation_native_morphology_0_1"
NATIVE_PACKET = "implementation/translation_native_morphology_v11_0_1.json"
NATIVE_ARTICLE_SHA256 = "ad972b7f1dbd9967945596db1c2c47f0d98cdcde41f81317cd3e4e355fab93ab"
GRAMMAR_SCHEMA = "uscan_operational_grammar_t15_v1"
GRAMMAR_PATH = "implementation/grammar_policy_t15.json"
CORE_PATH = "implementation/learner_core_additions_v11_0_2.json"
LEXICAL_INPUTS = (
    CORE_PATH,
    "artifacts/v11/learning/successor_expanded_preview_0_2/recommended-meanings.json",
    "artifacts/v11/learning/frequency_intent_learner_preview_0_4/recommended-meanings.json",
)
INPUTS = (*LEXICAL_INPUTS,
    "implementation/essential_time_batch_v11_0_1.json",
    "artifacts/v11/coverage/essential_time_0_1/source_packet_public_0_1.json",
    "artifacts/t12/final/grammar_function_lexicon_t15.json",
    "learner-site/data/curriculum.json",
    "artifacts/v11/learning/learner_edition_0_2/meaning-overlay.json",
    NATIVE_PACKET,
    SV_DA_PACKET,
    GRAMMAR_PATH,
)
OUTPUT = "learner-site/data/translation.json"
LANGUAGES = ("sv", "da", "nb")
HASH = re.compile(r"^[0-9a-f]{64}$")
SOURCE_NAMES = {
    "saldo", "dannet", "bokmaalsordboka", "uib_nb_lemma", "uib_nb",
    "uib_nb_historical", "saldo_morph", "dannet_cor",
}
POS = {
    "nn": "NOUN", "n": "NOUN", "noun": "NOUN", "vb": "VERB", "v": "VERB",
    "verb": "VERB", "av": "ADJ", "a": "ADJ", "adj": "ADJ",
    "adjective": "ADJ", "ab": "ADV", "adv": "ADV", "adverb": "ADV",
    "pp": "ADP", "prep": "ADP", "adp": "ADP", "adposition": "ADP",
    "pron": "PRON", "pronoun": "PRON", "conj": "CONJ",
    "cconj": "CONJ", "sconj": "CONJ", "intj": "INTJ", "num": "NUM",
}
PRESENT_TAGS = {
    ("sv", "saldo_morph"): "pres ind aktiv",
    ("da", "dannet_cor"): "vb.præs.akt",
    ("nb", "bokmaalsordboka"): "Pres",
}
MEANING_READY = {"recommended", "machine_recommended", "model_recommended", "adopted_intent"}
FORM_READY = {"usable", "selected", "selected_for_unpublished_preview"}
ROLE_SCHEMAS = {"uscan_grammar_function_lexicon_t15_v1", "uscan_learner_preview_0_1", "uscan_learner_meaning_overlay_0_2"}


class BuildError(ValueError):
    pass


def encoded(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def native_digest(value: object) -> str:
    """The selected core's exact full-article canonicalization, not encoded()."""
    payload = unicodedata.normalize("NFC", json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return digest(payload.encode("utf-8"))


def language(value: object) -> str | None:
    return {"sv": "sv", "da": "da", "no": "nb", "nb": "nb"}.get(value)


def normalized_pos(value: object) -> set[str]:
    values = value if isinstance(value, list) else [value]
    return {POS[str(item).casefold()] for item in values if str(item).casefold() in POS}


def text(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    if any(unicodedata.category(char) == "Cc" for char in value):
        return None
    return unicodedata.normalize("NFC", value)


def valid_hash(value: object) -> str | None:
    return value if isinstance(value, str) and HASH.fullmatch(value) else None


def witness(raw: dict, *, country: str | None = None, surface: str | None = None,
            selection_path: str) -> dict:
    """Copy allowlisted metadata only: never copy source definitions/examples."""
    record = raw.get("native_record", raw)
    if not isinstance(record, dict):
        raise BuildError("selected native record must be an object")
    sense_binding = record.get("related_native_sense_binding") or {}
    return {
        "country": language(country or record.get("country")),
        "surface": text(record.get("source_form") or record.get("native_form") or surface),
        "inflected_surface": text(record.get("source_inflected_form")),
        "raw_pos": record.get("source_pos_raw", record.get("source_pos")),
        "source": record.get("source", record.get("resource_id")),
        "source_sha256": valid_hash(raw.get("source_sha256", record.get("source_sha256"))),
        "record_sha256": valid_hash(raw.get("record_sha256") or record.get("record_sha256")
                                    or record.get("canonical_record_sha256")
                                    or record.get("source_record_sha256")),
        "article_sha256": valid_hash(record.get("article_source_sha256") or record.get("article_sha256")),
        "sense_id": text(record.get("source_sense_id") or record.get("sense_id")
                         or sense_binding.get("source_sense_id") or record.get("native_id")),
        "lexeme_id": text(record.get("source_lexeme_id") or record.get("lexeme_id")
                          or sense_binding.get("source_lexeme_id")),
        "member_id": text(record.get("member_id")),
        "source_tag": text(record.get("source_tag")),
        "evidence_class": record.get("evidence_class"),
        "selection_path": selection_path,
    }


def selected_witnesses(entry: dict, *, core: bool) -> list[dict]:
    """Adapt known selected-binding shapes, never search arbitrary nested text."""
    basis = entry.get("selected_source_basis")
    basis = basis if isinstance(basis, dict) else {}
    nested = basis.get("selected_native_witnesses_by_country")
    if nested is not None:
        if not isinstance(nested, dict):
            raise BuildError("selected_native_witnesses_by_country must be an object")
        return [witness(raw, country=country, selection_path="selected_native_witnesses_by_country")
                for country, items in sorted(nested.items()) for raw in items]
    related = basis.get("related_intent", {})
    if related.get("relationship_kind") == "versioned_identity_link_correction":
        refs = related.get("selected_native_witness_refs_by_country", {})
        return [witness(raw, country=country, selection_path="related_intent.selected_native_witness_refs_by_country")
                for country, raw in sorted(refs.items())]
    meaning_refs = basis.get("meaning_context_review", {}).get("native_intent_witness_refs")
    if meaning_refs is not None:
        forms = basis.get("native_forms_by_country", {})
        return [witness(raw, surface=forms.get(raw.get("country")),
                        selection_path="meaning_context_review.native_intent_witness_refs")
                for raw in meaning_refs]
    refs = entry.get("evidence_refs", basis.get("evidence_refs", []))
    # Core v0.2 has one explicitly chosen Bokmål sense per entry and predates
    # the `selected` boolean. Later overlays must explicitly select witnesses.
    return [witness(raw, selection_path="core_selected_sense" if core else "evidence_refs.selected")
            for raw in refs if (core and raw.get("selected") is not False) or raw.get("selected") is True]


def intent_id(entry: dict) -> str | None:
    basis = entry.get("selected_source_basis")
    basis = basis if isinstance(basis, dict) else {}
    return text(basis.get("related_intent", {}).get("stable_shared_intent_id")
                or basis.get("stable_shared_intent_id") or basis.get("intent_id")
                or basis.get("intent", {}).get("intent_id") or entry.get("intent_id"))


def readiness_problem(entry: dict) -> str | None:
    if entry.get("learner_eligible") is False or entry.get("text_preview_eligible") is False:
        return "entry_not_eligible"
    ready = entry.get("successor_readiness") or {}
    if ready.get("meaning", {}).get("status") not in MEANING_READY | {None}:
        return "meaning_not_ready"
    if ready.get("written_form", {}).get("status") not in FORM_READY | {None}:
        return "written_form_not_ready"
    basis = entry.get("selected_source_basis")
    if isinstance(basis, dict) and basis.get("consumer_decision_status") not in MEANING_READY | {None}:
        return "meaning_not_ready"
    return None


def invariant_time_witnesses(entry: dict, decisions: dict, packet: dict) -> list[dict] | None:
    """Recover exact public surfaces for already selected invariant expressions.

    The calendar interpretation and cross-tagset transfer are existing explicit
    decisions, not a general FUNCTION/POS exception. Public lexical retrieval
    hits do not replace a selected private sense.
    """
    choices = [row for row in decisions["decisions"] if row["proposal_id"] == entry["candidate_id"]]
    if not choices:
        return None
    if len(choices) != 1:
        raise BuildError("duplicate invariant-time decision")
    choice = choices[0]
    if (choice.get("status") != "machine_recommended" or choice.get("morphology") != "invariant_expression"
            or choice.get("decision_evidence_class") != "model_proposed"
            or choice.get("form") != entry.get("form") or choice.get("intent_id") != intent_id(entry)
            or choice.get("pos") != "FUNCTION" or entry.get("pos") != "FUNCTION"):
        raise BuildError("invariant-time decision conflicts with the selected target entry")
    groups = [group for group in packet["packets"] if group["intent_id"] == choice["intent_id"]]
    if len(groups) != 1:
        raise BuildError("invariant-time selected source packet is missing or duplicated")
    basis = entry["selected_source_basis"]
    if basis.get("intent", {}).get("source_row_sha256") != digest(encoded(choice)):
        raise BuildError("invariant-time target is bound to a different decision record")
    chosen_ids = set(basis["selected_source_witnesses"])
    refs = {row["witness_id"]: row for row in entry["evidence_refs"] if row.get("selected") is True}
    output = []
    for record in groups[0]["witnesses"]:
        if record["id"] not in chosen_ids:
            continue
        ref = refs.get(record["id"])
        resource = record["resource"]
        snapshot = packet["sources"][resource]["sha256"]
        selected_forms = choice["native_forms"].get(record["country"], [])
        selected_forms = selected_forms if isinstance(selected_forms, list) else [selected_forms]
        form_matches = record["native_form"] in selected_forms
        if resource == "lexin" and record["native_form"] is None:
            # Public copies carry only a form hash for restricted witnesses.
            form_matches = record.get("native_form_sha256") in {digest(encoded(form)) for form in selected_forms}
        if (not ref or ref["record_sha256"] != record["sha256"] or ref["source_sha256"] != snapshot
                or basis["source_files_sha256"][resource] != snapshot
                or record["country"] != ref["country"] or record["source_pos"] != ref["source_pos"]
                or not form_matches
                or record.get("exact_citation") is not True or record.get("aggregate") is not False):
            raise BuildError("invariant-time selected witness binding mismatch")
        output.append(witness({**ref, "native_form": record["native_form"],
                               "source_lexeme_id": record["native_lexeme_id"]},
                              selection_path="selected_invariant_time_witness"))
    if len(output) != len(chosen_ids):
        raise BuildError("invariant-time selected witnesses are incomplete")
    return output


def native_scope(core: dict) -> list[dict]:
    if core.get("schema") != "uscan_learner_core_additions_0_2":
        raise BuildError("native morphology requires the selected core schema")
    return [row for row in core["entries"] if row.get("pos") == "VERB"
            and isinstance(row.get("project_inflection"), dict)
            and all(text(row["project_inflection"].get(slot)) for slot in ("infinitive", "present", "past"))]


def sv_da_native_scope(current: dict, hashes: dict) -> list[dict]:
    """Only final selected native verb senses can acquire source morphology.

    Comparison headwords and morphology-only witnesses are not meaning anchors.
    Missing native identities remain in this scope for explicit source holds;
    missing project cells are evaluated separately when consuming observations.
    """
    scope = {}
    for candidate, (entry, path, core) in sorted(current.items()):
        if normalized_pos(entry.get("pos")) != {"VERB"}:
            continue
        for ref in selected_witnesses(entry, core=core):
            lang = ref["country"]
            if (lang not in {"sv", "da"} or ref["source"] != {"sv": "saldo", "da": "dannet"}[lang]
                    or ref["source_tag"] or normalized_pos(ref["raw_pos"]) != {"VERB"}):
                continue
            key = (candidate, lang, ref["source"], ref["sense_id"], ref["lexeme_id"], ref["surface"])
            scope_id = "native_sv_da_" + digest(encoded(key))[:24]
            row = {
                "scope_id": scope_id, "candidate_id": candidate, "source_language": lang,
                "selected_entry_sha256": digest(encoded(entry)),
                "selected_input_ref": {"path": path, "sha256": hashes[path]},
                "selected_source_ref": ref,
            }
            if scope_id in scope and scope[scope_id] != row:
                raise BuildError("selected SV/DA native identity has conflicting source bindings")
            scope[scope_id] = row
    return [scope[key] for key in sorted(scope)]


def sv_da_packet_mappings(packet: dict, packet_path: str, current: dict,
                          hashes: dict) -> tuple[list[dict], list[dict], dict]:
    try:
        entries = validate_sv_da_packet(packet, sv_da_native_scope(current, hashes))
    except ValueError as exc:
        raise BuildError(f"SV/DA native morphology: {exc}") from exc
    mappings, withheld = [], []
    for row in entries:
        candidate, lang = row["candidate_id"], row["source_language"]
        entry, path, _ = current[candidate]
        input_ref = {"path": path, "sha256": hashes[path]}
        selected = row["selected_source_ref"]
        if row.get("hold_reason"):
            withheld.append({"candidate_id": candidate, "source_language": lang,
                             "source_text": selected["surface"], "reason": row["hold_reason"],
                             "source_ref": selected, "input_ref": input_ref,
                             "scope_id": row["scope_id"]})
            continue
        for form in row["forms"]:
            slot, surface = form["slot"], form["source_text"]
            inflection = entry.get("project_inflection") or {}
            reason = readiness_problem(entry)
            if (entry.get("pos") != "VERB" or not text(entry.get("form"))
                    or inflection.get("infinitive") != entry["form"] or not text(inflection.get(slot))):
                reason = reason or "target_slot_not_selected"
            if not text(entry.get("english_definition")):
                reason = reason or "scoped_meaning_missing"
            source_refs = form["native_records"]
            if reason:
                withheld.append({"candidate_id": candidate, "source_language": lang,
                                 "source_text": surface, "reason": reason, "source_slot": slot,
                                 "source_ref": source_refs[0], "input_ref": input_ref,
                                 "scope_id": row["scope_id"]})
                continue
            output = text(inflection[slot])
            key = (candidate, lang, surface, output, slot, selected["sense_id"])
            mappings.append({
                "id": "translation_" + digest(encoded(key))[:24], "source_language": lang,
                "source_text": surface, "target_text": output, "candidate_id": candidate,
                "intent_id": intent_id(entry), "pos": "VERB", "source_slot": slot, "target_slot": slot,
                "evidence_class": "model_proposed", "kind": "lexical_candidate",
                "source_kind": "native_morphology_observation", "origin": "typed_native_morphology",
                "meaning": text(entry["english_definition"]), "source_refs": source_refs,
                "input_ref": input_ref,
                "supporting_input_refs": [{"path": packet_path, "sha256": hashes[packet_path]}, input_ref],
                "limitations": ["sense_in_context_not_disambiguated", "finite_form_does_not_license_clause_frame"],
            })
    return mappings, withheld, {
        "source_languages": ["sv", "da"], "slots": ["present", "past"],
        "selected_source_rows": len(entries),
        "source_candidate_rows": len({row["candidate_id"] for row in entries}),
        "source_typed_forms": sum(len(row["forms"]) for row in entries),
        "source_hold_rows": sum(bool(row.get("hold_reason")) for row in entries),
        "eligible_mappings": len(mappings), "withheld_records": len(withheld),
        "frame_eligibility": None,
    }


def selected_core_native_ref(entry: dict) -> tuple[dict, str, str]:
    refs = [ref for ref in entry.get("evidence_refs", [])
            if ref.get("resource_id") == "uib_nb_lemma" and language(ref.get("country")) == "nb"
            and ref.get("selected") is not False and normalized_pos(ref.get("source_pos")) == {"VERB"}]
    if len(refs) != 1:
        raise BuildError("native morphology needs one selected typed core lemma binding")
    ref = refs[0]
    member = re.fullmatch(r"bm:(\d+):(\d+)", ref.get("member_id", ""))
    sense = re.fullmatch(r"bmdef:(\d+):(\d+)", ref.get("source_sense_id", ""))
    if (not member or not sense or member[1] != sense[1] or not text(ref.get("native_form"))
            or any(not valid_hash(ref.get(key)) for key in ("source_sha256", "article_source_sha256", "canonical_record_sha256"))):
        raise BuildError("native morphology selected source identity is incomplete")
    return ref, member[1], member[2]


def native_definition(nodes: list, wanted: str) -> list[dict]:
    # A nested sub-article has its own definition IDs. Never search into it.
    found = []
    for node in nodes:
        if isinstance(node, dict) and node.get("type_") == "definition":
            if str(node.get("id")) == wanted:
                found.append(node)
            found.extend(native_definition(node.get("elements", []), wanted))
    return found


def build_native_packet(core_path: str, core_bytes: bytes, article_bytes: bytes) -> dict:
    """Extract typed slots only after full selected article identity is proved.

    The raw snapshot may be the core's recorded historical reference. The
    complete canonical article must still be identical to the selected record;
    a surviving numeric ID or equal lemma is never a cross-snapshot bridge.
    """
    core = json.loads(core_bytes)
    rows = native_scope(core)
    source_info = core.get("source_hashes", {}).get("uib_nb_article_json_gz", {})
    snapshot_hash = digest(article_bytes)
    allowed = {valid_hash(source_info.get(key)) for key in ("actual_sha256", "reference_expected_sha256")}
    if snapshot_hash not in allowed:
        raise BuildError("native morphology source snapshot is not pinned by the selected core")
    try:
        articles = json.loads(gzip.decompress(article_bytes))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise BuildError("native morphology article snapshot is not valid gzipped JSON") from exc
    if not isinstance(articles, dict):
        raise BuildError("native morphology article snapshot must be keyed by article ID")
    entries = []
    ignored = Counter()
    for entry in sorted(rows, key=lambda row: row["candidate_id"]):
        ref, article_id, lemma_id = selected_core_native_ref(entry)
        article = articles.get(article_id)
        if (not isinstance(article, dict) or native_digest(article) != ref["canonical_record_sha256"]
                or ref["article_source_sha256"] != source_info.get("actual_sha256")):
            raise BuildError("native morphology full selected article identity differs")
        # This pinned UiB snapshot leaves article.word_class null. Its exact
        # selected lemma's paradigm_info.tags supplies the typed native POS.
        if article.get("word_class") not in {None, "VERB"}:
            raise BuildError("native morphology source article contradicts the verb POS")
        lemmas = [(index, row) for index, row in enumerate(article.get("lemmas", []))
                  if str(row.get("id")) == lemma_id and row.get("lemma") == ref["native_form"]]
        definitions = native_definition(article.get("body", {}).get("definitions", []), ref["source_sense_id"].split(":")[-1])
        if len(lemmas) != 1 or len(definitions) != 1:
            raise BuildError("native morphology selected lemma or native definition is missing or duplicated")
        lemma_index, lemma = lemmas[0]
        forms = defaultdict(list)
        for paradigm_index, paradigm in enumerate(lemma.get("paradigm_info", [])):
            if paradigm.get("to") is not None:
                ignored["closed_paradigm"] += 1
                continue
            if paradigm.get("tags") != ["VERB"]:
                raise BuildError("native morphology paradigm POS does not match the selected verb")
            for form_index, observed in enumerate(paradigm.get("inflection", [])):
                tags = observed.get("tags")
                slot = {("Pres",): "present", ("Past",): "past"}.get(tuple(tags) if isinstance(tags, list) else ())
                if slot is None:
                    ignored["outside_active_present_past_scope"] += 1
                    continue
                surface = text(observed.get("word_form"))
                if not surface:
                    ignored["empty_typed_source_slot"] += 1
                    continue
                forms[(slot, surface)].append({
                    "tags": tags, "word_form": observed["word_form"],
                    "record_sha256": native_digest(observed),
                    "source_pointer": f"/{article_id}/lemmas/{lemma_index}/paradigm_info/{paradigm_index}/inflection/{form_index}",
                    "paradigm_id": paradigm.get("paradigm_id"), "paradigm_tags": paradigm["tags"],
                    "paradigm_from": paradigm.get("from"), "paradigm_to": paradigm.get("to"),
                    "paradigm_standardisation": paradigm.get("standardisation"),
                })
        if {slot for slot, _ in forms} != {"present", "past"}:
            raise BuildError("native morphology selected verb lacks typed present or past source evidence")
        entries.append({
            "candidate_id": entry["candidate_id"], "source_language": "nb", "source_pos_raw": "VERB",
            "source_pos_basis": "selected_lemma.paradigm_info.tags", "article_pos_raw": article.get("word_class"),
            "source_lemma": ref["native_form"], "source_lexeme_id": lemma_id,
            "source_sense_id": ref["source_sense_id"], "article_id": article_id,
            "article_record_sha256": ref["canonical_record_sha256"],
            "lemma_record_sha256": native_digest(lemma), "definition_record_sha256": native_digest(definitions[0]),
            "selected_entry_sha256": digest(encoded(entry)),
            "selected_source_ref": {key: ref[key] for key in (
                "member_id", "source_sha256", "article_source_sha256", "canonical_record_sha256")},
            "forms": [{"source_text": surface, "slot": slot, "native_records": records}
                      for (slot, surface), records in sorted(forms.items())],
        })
    return {
        "schema": NATIVE_SCHEMA, "evidence_class": "source_attested",
        "scope": "Typed native present/past observations for already selected explicit core verb paradigms; no target form, meaning or clause frame is selected here.",
        "source": {"source": "bokmaalsordboka", "source_sha256": snapshot_hash,
                   "source_url": source_info.get("url"), "language": "nb"},
        "selected_input_ref": {"path": core_path, "sha256": digest(core_bytes)},
        "identity_bridge": "Exact NFC compact sorted-JSON hash of the complete native article equals the selected core article hash, even where the containing snapshot differs.",
        "canonicalization": "NFC UTF-8 JSON, ensure_ascii=False, sort_keys=True, separators=(',', ':')",
        "entries": entries,
        "counts": {"selected_verbs": len(entries), "unique_typed_forms": sum(len(row["forms"]) for row in entries),
                   "source_slot_observations": sum(len(form["native_records"]) for row in entries for form in row["forms"]),
                   "outside_scope": dict(sorted(ignored.items()))},
        "limits": {"cross_country_equivalence": None, "frame_eligibility": None,
                   "source_morphology_attests_project_form": False},
    }


def native_packet_mappings(packet: dict, packet_path: str, current: dict, hashes: dict,
                           core_inputs: dict) -> tuple[list[dict], list[dict], dict]:
    limits = packet.get("limits")
    if (limits != {"cross_country_equivalence": None, "frame_eligibility": None,
                   "source_morphology_attests_project_form": False}
            or limits.get("source_morphology_attests_project_form") is not False):
        raise BuildError("native morphology packet evidence limits differ")
    selected_ref = packet.get("selected_input_ref") or {}
    core_path = selected_ref.get("path")
    if core_path not in core_inputs or selected_ref.get("sha256") != hashes[core_path]:
        raise BuildError("native morphology packet is bound to different selected core bytes")
    core = core_inputs[core_path]
    origin_by_id = {row["candidate_id"]: row for row in native_scope(core)}
    entries = packet.get("entries", [])
    if (len(entries) != len(origin_by_id) or {row.get("candidate_id") for row in entries} != set(origin_by_id)
            or packet.get("evidence_class") != "source_attested"):
        raise BuildError("native morphology packet selected cohort differs")
    snapshot = (packet.get("source") or {}).get("source_sha256")
    source_info = core.get("source_hashes", {}).get("uib_nb_article_json_gz", {})
    if (not valid_hash(snapshot) or snapshot not in {source_info.get("actual_sha256"), source_info.get("reference_expected_sha256")}
            or packet["source"].get("source") != "bokmaalsordboka" or packet["source"].get("language") != "nb"):
        raise BuildError("native morphology packet source snapshot is not pinned")
    mappings, withheld = [], []
    source_forms = 0
    source_observations = 0
    for row in entries:
        candidate = row["candidate_id"]
        origin = origin_by_id[candidate]
        selected, article_id, lemma_id = selected_core_native_ref(origin)
        expected_ref = {key: selected[key] for key in ("member_id", "source_sha256", "article_source_sha256", "canonical_record_sha256")}
        if (row.get("selected_entry_sha256") != digest(encoded(origin)) or row.get("selected_source_ref") != expected_ref
                or row.get("source_language") != "nb" or row.get("source_pos_raw") != "VERB"
                or row.get("source_pos_basis") != "selected_lemma.paradigm_info.tags"
                or row.get("article_pos_raw") not in {None, "VERB"}
                or row.get("source_lemma") != selected["native_form"] or row.get("source_sense_id") != selected["source_sense_id"]
                or row.get("source_lexeme_id") != lemma_id or row.get("article_id") != article_id
                or row.get("article_record_sha256") != selected["canonical_record_sha256"]
                or any(not valid_hash(row.get(key)) for key in ("lemma_record_sha256", "definition_record_sha256"))):
            raise BuildError("native morphology full article or selected record identity is unbound")
        entry, path, is_core = current[candidate]
        input_ref = {"path": path, "sha256": hashes[path]}
        anchors = selected_witnesses(entry, core=is_core)
        linked = any(
            anchor["country"] == "nb" and anchor["sense_id"] == row["source_sense_id"]
            and anchor["surface"] == row["source_lemma"] and normalized_pos(anchor["raw_pos"]) == {"VERB"}
            and not anchor["source_tag"] and (
                (anchor["source"] == "uib_nb_lemma" and anchor["member_id"] == selected["member_id"]
                 and anchor["source_sha256"] == selected["source_sha256"]
                 and anchor["article_sha256"] == selected["article_source_sha256"]
                 and anchor["record_sha256"] == selected["canonical_record_sha256"])
                or (anchor["source"] == "bokmaalsordboka" and anchor["lexeme_id"] == lemma_id
                    and anchor["source_sha256"] == snapshot)
            ) for anchor in anchors)
        seen_forms, seen_pointers = set(), set()
        for form in row.get("forms", []):
            slot, surface = form.get("slot"), text(form.get("source_text"))
            tags = {"present": ["Pres"], "past": ["Past"]}.get(slot)
            if not tags or not surface or (slot, surface) in seen_forms or not form.get("native_records"):
                raise BuildError("native morphology slot is missing, duplicated or unsupported")
            seen_forms.add((slot, surface))
            source_forms += 1
            source_refs = []
            for observed in form["native_records"]:
                source_observations += 1
                pointer = observed.get("source_pointer")
                if (observed.get("tags") != tags or observed.get("word_form") != surface
                        or observed.get("record_sha256") != native_digest({"tags": tags, "word_form": surface})
                        or not isinstance(pointer, str)
                        or not re.fullmatch(rf"/{article_id}/lemmas/\d+/paradigm_info/\d+/inflection/\d+", pointer)
                        or pointer in seen_pointers or observed.get("paradigm_tags") != ["VERB"]
                        or observed.get("paradigm_to") is not None):
                    raise BuildError("native morphology observation or typed source slot is unbound")
                seen_pointers.add(pointer)
                source_refs.append({
                    "country": "nb", "source": "bokmaalsordboka", "source_sha256": snapshot,
                    "source_sense_id": row["source_sense_id"], "source_lexeme_id": lemma_id,
                    "source_pos_raw": "VERB", "source_tag": tags[0], "native_tags": tags,
                    "record_sha256": observed["record_sha256"], "source_pointer": pointer,
                    "article_record_sha256": row["article_record_sha256"],
                    "lemma_record_sha256": row["lemma_record_sha256"],
                    "selected_article_source_sha256": selected["article_source_sha256"],
                    "selected_lemma_source_sha256": selected["source_sha256"],
                    "identity_bridge": "exact_complete_article_record", "evidence_class": "source_attested",
                    "attests_project_form": False, "selection_path": "typed_native_morphology_packet",
                })
            inflection = entry.get("project_inflection") or {}
            reason = readiness_problem(entry)
            if not linked:
                reason = reason or "native_morphology_selected_binding_superseded"
            if entry.get("pos") != "VERB" or inflection.get("infinitive") != entry.get("form") or not text(inflection.get(slot)):
                reason = reason or "target_slot_not_selected"
            if not text(entry.get("english_definition")):
                reason = reason or "scoped_meaning_missing"
            if reason:
                withheld.append({"candidate_id": candidate, "source_language": "nb", "source_text": surface,
                                 "reason": reason, "source_slot": slot, "source_ref": source_refs[0], "input_ref": input_ref})
                continue
            output = text(inflection[slot])
            key = (candidate, "nb", surface, output, slot, row["source_sense_id"])
            mappings.append({
                "id": "translation_" + digest(encoded(key))[:24], "source_language": "nb",
                "source_text": surface, "target_text": output, "candidate_id": candidate,
                "intent_id": intent_id(entry), "pos": "VERB", "source_slot": slot, "target_slot": slot,
                "evidence_class": "model_proposed", "kind": "lexical_candidate",
                "source_kind": "native_morphology_observation", "origin": "typed_native_morphology",
                "meaning": text(entry.get("english_definition")), "source_refs": source_refs,
                "input_ref": input_ref, "supporting_input_refs": [
                    {"path": packet_path, "sha256": hashes[packet_path]}, {"path": core_path, "sha256": hashes[core_path]}],
                "limitations": ["sense_in_context_not_disambiguated", "finite_form_does_not_license_clause_frame"],
            })
        if {slot for slot, _ in seen_forms} != {"present", "past"}:
            raise BuildError("native morphology packet omits a required typed tense")
    if (packet.get("counts", {}).get("selected_verbs") != len(entries)
            or packet["counts"].get("unique_typed_forms") != source_forms
            or packet["counts"].get("source_slot_observations") != source_observations):
        raise BuildError("native morphology packet counts differ from its typed records")
    return mappings, withheld, {
        "source_candidate_rows": len(entries), "source_typed_forms": source_forms,
        "eligible_mappings": len(mappings), "withheld_records": len(withheld),
        "source_language": "nb", "slots": ["present", "past"], "source_sha256": snapshot,
        "frame_eligibility": None,
    }


def controlled_clause_metadata(grammar: dict, grammar_path: str, current: dict,
                               mappings: list[dict], hashes: dict) -> dict:
    required_syntax = {"main_clause": "finite verb second constituent (V2)",
                       "main_negation": "ikke after finite; weak object pronoun before ikke",
                       "yes_no_question": "finite verb before subject", "order": "SVO"}
    if (grammar.get("schema") != GRAMMAR_SCHEMA
            or any(grammar.get("syntax", {}).get(key) != value for key, value in required_syntax.items())):
        raise BuildError("controlled clauses require the existing operational grammar guards")
    grammar_ref = {"path": grammar_path, "sha256": hashes[grammar_path]}
    predicates = []
    selected = current.get("usl02_core_sleep")
    if selected:
        entry, path, _ = selected
        basis = entry.get("selected_source_basis")
        related = basis.get("related_intent", {}) if isinstance(basis, dict) else {}
        expected_senses = {"sv": "sova..1", "da": "sense-21077374", "nb": "bmdef:55740:2"}
        admitted = (not readiness_problem(entry) and entry.get("pos") == "VERB"
                    and intent_id(entry) == "usi_b92761b9921fdfa95cdc301a"
                    and related.get("selected_native_senses") == expected_senses
                    and related.get("relationship_evidence_class") == "model_proposed"
                    and related.get("relationship_kind") == "broader_learner_meaning_covers_narrower_person_focused_use")
        if admitted:
            scope_ref = {"path": path, "sha256": hashes[path]}
            for lang, slot in ((lang, slot) for lang in LANGUAGES for slot in ("present", "past")):
                verbs = [row for row in mappings if row["candidate_id"] == entry["candidate_id"]
                         and row["source_language"] == lang and row["source_slot"] == row["target_slot"] == slot
                         and row["pos"] == "VERB"
                         and all(ref["source_sense_id"] == expected_senses[lang] for ref in row["source_refs"])]
                if not verbs:
                    continue
                temporal_candidates = {"usdev_essential_today_0_1": "essential.time.today"}
                if slot == "past":
                    temporal_candidates["usdev_essential_yesterday_0_1"] = "essential.time.yesterday"
                temporal_ids = [row["id"] for row in mappings if row["source_language"] == lang
                                and row["candidate_id"] in temporal_candidates
                                and row["intent_id"] == temporal_candidates[row["candidate_id"]]
                                and row["pos"] == "FUNCTION" and row["kind"] == "phrase"
                                and row["source_slot"] == row["target_slot"] == "invariant_expression"]
                refs = {encoded(grammar_ref): grammar_ref, encoded(scope_ref): scope_ref}
                for verb in verbs:
                    for ref in verb.get("supporting_input_refs", []):
                        refs[encoded(ref)] = ref
                predicates.append({
                    "candidate_id": entry["candidate_id"], "intent_id": intent_id(entry), "source_language": lang,
                    "source_slot": slot, "target_slot": slot, "frame": "intransitive_no_complement",
                    "mapping_ids": sorted(row["id"] for row in verbs), "temporal_mapping_ids": sorted(temporal_ids),
                    "origin": "existing_selected_intent_scope", "scope_input_ref": scope_ref,
                    "scope_record_sha256": digest(encoded(related)), "frame_evidence_class": "model_proposed",
                    "input_refs": [refs[key] for key in sorted(refs)],
                })
    # UiO example 5 supplies an affirmative past declarative with a bare bread
    # object; example 15 supplies an affirmative present yes/no question.
    # Other tense/pattern combinations, temporal V2 and optional negation are
    # model-proposed compositions with project grammar and time/function mappings.
    # Bokmålsordboka senses bind the verb and object independently below.
    eat = current.get("usl02_core_eat")
    bread = current.get("usl02_core_bread")
    if eat and bread and not readiness_problem(eat[0]) and not readiness_problem(bread[0]):
        objects = [row for row in mappings if row["candidate_id"] == "usl02_core_bread"
                   and row["source_language"] == "nb" and row["pos"] == "NOUN"
                   and row["source_slot"] == row["target_slot"] == "citation"
                   and row["source_text"] == row["target_text"] == "brød"
                   and row["source_refs"] and all(ref["source_sense_id"] == "bmdef:7884:2" for ref in row["source_refs"])]
        for slot, form in (("present", "spiser"), ("past", "spiste")):
            verbs = [row for row in mappings if row["candidate_id"] == "usl02_core_eat"
                     and row["source_language"] == "nb" and row["pos"] == "VERB"
                     and row["source_slot"] == row["target_slot"] == slot
                     and row["source_text"] == row["target_text"] == form
                     and row["source_refs"] and all(ref["source_sense_id"] == "bmdef:56144:2" for ref in row["source_refs"])]
            if len(objects) != 1 or len(verbs) != 1:
                continue
            scope_ref = {"path": eat[1], "sha256": hashes[eat[1]]}
            refs = {encoded(ref): ref for ref in [grammar_ref, scope_ref, objects[0]["input_ref"],
                                                    *verbs[0].get("supporting_input_refs", [])]}
            temporal_ids = [row["id"] for row in mappings if row["source_language"] == "nb"
                            and row["intent_id"] in ({"essential.time.today", "essential.time.yesterday"} if slot == "past" else {"essential.time.today"})
                            and row["pos"] == "FUNCTION" and row["kind"] == "phrase"
                            and row["source_slot"] == row["target_slot"] == "invariant_expression"]
            predicates.append({"candidate_id": "usl02_core_eat", "intent_id": verbs[0]["intent_id"],
                "source_language": "nb", "source_slot": slot, "target_slot": slot,
                "frame": "selected_bread_object", "mapping_ids": [verbs[0]["id"]],
                "object_mapping_ids": [objects[0]["id"]], "temporal_mapping_ids": sorted(temporal_ids),
                "origin": "existing_selected_intent_scope", "scope_input_ref": scope_ref,
                "frame_evidence_class": "model_proposed", "input_refs": [refs[key] for key in sorted(refs)],
                "syntax_evidence": {"url": "https://www.hf.uio.no/ilos/tjenester/kunnskap/sprak/tsjekkisk/tsjekkisk2012/kapitler/leksjon02-1.html",
                    "page_sha256": "98c9092f40f7405fe5ff16d72898d84dda99b6861c7d755f285a0ffe67204f4c",
                    "page_bytes": 38984, "section": "2.1.1", "examples": [5, 15],
                    "cell_sha256": ["346476f7b80443d8a9b43a56b18e0ffa554c78b797201eeb0cbefd7937e2f599", "76370bd09a24399be7de706c69320013c7744caa93f573e1d3561ec6b3897486"],
                    "normalization": "HTMLParser cell text nodes concatenated; whitespace runs to ASCII space; UTF-8",
                    "scope": "Example 5 supplies an affirmative past declarative with bare bread object; example 15 an affirmative present yes/no question. Other tense/pattern combinations, temporal V2, and optional negation are model-proposed compositions with accepted project grammar and time/function mappings. UiO does not attest Bokmål grammar or the independently selected Bokmålsordboka senses"}})
    return {
        "schema": "uscan_controlled_clauses_0_1", "evidence_class": "model_proposed",
        "grammar_input_refs": [grammar_ref],
        "patterns": [f"{pattern}_{slot}_intransitive" for slot in ("present", "past")
                     for pattern in ("declarative", "question", "temporal_v2")]
                    + [f"{pattern}_{slot}_bread_object" for slot in ("present", "past")
                       for pattern in ("declarative", "question", "temporal_v2")],
        "predicates": predicates,
        "limits": {"general_sentence_translation": False, "sense_in_context_verified": False,
                   "object_frames": "selected_bread_only", "subordinate_clauses": False, "compound_tenses": False},
    }


def declared_role_mappings(role_inputs: dict, current: dict, hashes: dict) -> tuple[list[dict], list[dict], dict]:
    """Consume existing project role declarations, never native-sense witnesses.

    The historical target snapshot is used only for exact operational roles
    retained by the current grammar. Both successor overlays and the learner
    meaning overlay must contain no replacement for an admitted candidate.
    All declared roles participate in collision detection, including roles
    outside this small adapter's scope.
    """
    declarations, declaration_path = role_inputs["uscan_grammar_function_lexicon_t15_v1"]
    targets, target_path = role_inputs["uscan_learner_preview_0_1"]
    meaning_overlay, overlay_path = role_inputs["uscan_learner_meaning_overlay_0_2"]
    if declarations.get("status") != "operational_symbols_not_open_class_core":
        raise BuildError("function declaration is not the operational-role schema")
    declared = {}
    competing = defaultdict(set)
    for row in declarations["entries"]:
        role = text(row.get("semantic_role"))
        key = (role, text(row.get("symbol")))
        if not all(key) or key in declared:
            raise BuildError("function declaration role/symbol missing or duplicated")
        declared[key] = row
        for lang, surfaces in row.get("source_forms", {}).items():
            if lang not in LANGUAGES or not isinstance(surfaces, list) or any(not text(value) for value in surfaces):
                raise BuildError("function declaration source forms are not typed language arrays")
            for surface in surfaces:
                competing[(lang, text(surface).casefold())].add(role)
    target_by_id = {row["candidate_id"]: row for row in targets["entries"]}
    if len(target_by_id) != len(targets["entries"]):
        raise BuildError("function target lookup has duplicate candidate identities")
    selected_rows = [row for (role, _), row in declared.items()
                     if role.startswith("pronoun.") or role in {"negation", "cardinal.9"}]
    selected_by_role = {row["semantic_role"]: row for row in selected_rows}
    if len(selected_by_role) != len(selected_rows):
        raise BuildError("selected function role has multiple project symbols")
    selected = set(selected_by_role)
    replacement_ids = set()
    change_rows = [row for row, _, _ in current.values()]
    change_rows += meaning_overlay.get("entries", []) + meaning_overlay.get("extra_source_annotations", [])
    for row in change_rows:
        replacement_ids.update(value for value in (row.get("candidate_id"), row.get("legacy_candidate_id")) if value)
        basis = row.get("selected_source_basis")
        if isinstance(basis, dict):
            replacement_ids.update(basis.get("identity_resolution", {}).get("legacy_candidate_ids", []))
    candidates = {}
    owner_symbols = {"pronoun.2pl.subject": "ni", "cardinal.9": "nio"}
    for role in sorted(selected):
        row = selected_by_role[role]
        candidate = role + ":" + row["symbol"]
        target = target_by_id.get(candidate)
        problem = None
        if role in owner_symbols and row["symbol"] != owner_symbols[role]:
            problem = "role_owner_selection_conflict"
        expected_class = "owner_selected" if role in owner_symbols else "model_proposed"
        if (row.get("semantic_role_status") != "native_POS_person_number_case_and_exact_ambiguous_entry_guarded"
                or row.get("semantic_role_evidence_class") != "model_proposed"
                or row.get("evidence_class") != expected_class):
            problem = problem or "role_declaration_evidence_not_supported"
        if (not target or target.get("form") != row["symbol"] or target.get("pos") != "FUNCTION"
                or target.get("stream") != "grammar_functions" or target.get("english_provenance") != "role_interpretation"
                or not text(target.get("english_definition")) or target.get("text_preview_eligible") is False):
            problem = problem or "role_target_binding_missing_or_changed"
        if candidate in replacement_ids:
            problem = problem or "role_has_superseding_learner_record"
        candidates[role] = (row, candidate, target, problem)
    admitted_roles = {role for role, (_, _, _, problem) in candidates.items() if problem is None}
    mappings, withheld = [], []
    for role, (row, candidate, target, problem) in sorted(candidates.items()):
        input_ref = {"path": declaration_path, "sha256": hashes[declaration_path]}
        source_ref = {
            "source": "project_grammar_role_declaration", "source_kind": "project_declaration",
            "source_sha256": hashes[declaration_path], "record_sha256": digest(encoded(row)),
            "role_id": role, "source_sense_id": None, "source_lexeme_id": None,
            "evidence_class": "model_proposed", "attests_project_form": False,
        }
        for lang in LANGUAGES:
            surfaces = row.get("source_forms", {}).get(lang, [])
            if not surfaces:
                withheld.append({"candidate_id": candidate, "source_language": lang, "source_text": None,
                                 "reason": problem or "role_source_form_missing", "source_ref": source_ref, "input_ref": input_ref})
            for surface in sorted(set(text(value) for value in surfaces)):
                rivals = competing[(lang, surface.casefold())]
                collision = not rivals.issubset(admitted_roles)
                reason = problem or ("role_surface_has_unhandled_competitor" if collision else None)
                if reason:
                    withheld.append({"candidate_id": candidate, "source_language": lang, "source_text": surface,
                                     "reason": reason, "competing_roles": sorted(rivals),
                                     "source_ref": source_ref, "input_ref": input_ref})
                    continue
                key = (candidate, lang, surface, row["symbol"], role)
                mappings.append({
                    "id": "translation_" + digest(encoded(key))[:24], "source_language": lang,
                    "source_text": surface, "target_text": row["symbol"], "candidate_id": candidate,
                    "intent_id": None, "role_id": role, "pos": "FUNCTION", "source_slot": role, "target_slot": role,
                    "evidence_class": "model_proposed", "target_evidence_class": row["evidence_class"],
                    "source_kind": "project_declaration", "origin": "function_role_declaration", "kind": "lexical_candidate",
                    "meaning": target["english_definition"], "source_refs": [{**source_ref, "country": lang}],
                    "input_ref": input_ref,
                    "supporting_input_refs": [{"path": name, "sha256": hashes[name]} for name in (target_path, overlay_path)],
                    "limitations": ["role_in_context_not_disambiguated", "declaration_not_native_sense_attestation",
                                     "sentence_grammar_not_transferred"],
                })
    return mappings, withheld, {
        "source_declaration_rows": len(declared), "selected_scope_rows": len(selected),
        "selected_candidate_ids": sorted(candidate for _, candidate, _, _ in candidates.values()),
        "source_kind": "project_declaration", "evidence_class": "model_proposed",
        "scope": "Historical operational function declarations retained by the current grammar; exact historical role/form lookup with no matching replacement in the learner meaning overlay or either consumed successor overlay. Not the full current lexicon.",
        "mappings": len(mappings), "mapped_candidate_rows": len({row["candidate_id"] for row in mappings}),
        "withheld_records": len(withheld), "target_snapshot_entries": len(targets["entries"]),
    }


def build_bundle(inputs: list[tuple[str, bytes]]) -> dict:
    """Build from ordered source snapshots; latest whole record takes precedence."""
    if not inputs:
        raise BuildError("at least one input is required")
    hashes: dict[str, str] = {}
    current: dict[str, tuple[dict, str, bool]] = {}
    superseded = []
    input_count = 0
    time_inputs = {}
    role_inputs = {}
    core_inputs = {}
    native_input = None
    sv_da_input = None
    grammar_input = None
    for path, payload in inputs:
        if path in hashes:
            raise BuildError(f"duplicate input path: {path}")
        hashes[path] = digest(payload)
        try:
            document = json.loads(payload)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise BuildError(f"invalid JSON input: {path}") from exc
        core = isinstance(document, dict) and document.get("schema") == "uscan_learner_core_additions_0_2"
        if isinstance(document, dict) and document.get("schema") == NATIVE_SCHEMA:
            if native_input is not None:
                raise BuildError("duplicate native morphology packet")
            native_input = (document, path)
            continue
        if isinstance(document, dict) and document.get("schema") == SV_DA_SCHEMA:
            if sv_da_input is not None:
                raise BuildError("duplicate SV/DA native morphology packet")
            sv_da_input = (document, path)
            continue
        if isinstance(document, dict) and document.get("schema") == GRAMMAR_SCHEMA:
            if grammar_input is not None:
                raise BuildError("duplicate controlled grammar input")
            grammar_input = (document, path)
            continue
        if isinstance(document, dict) and document.get("schema") in ROLE_SCHEMAS:
            schema = document["schema"]
            if schema in role_inputs:
                raise BuildError("duplicate function-role supporting input")
            role_inputs[schema] = (document, path)
            continue
        if isinstance(document, dict) and document.get("schema") in {"uscan_essential_time_batch_0_1", "uscan_time_source_packet_0_1"}:
            schema = document["schema"]
            if schema in time_inputs:
                raise BuildError("duplicate invariant-time input")
            time_inputs[schema] = (document, path)
            continue
        if not core and not isinstance(document, list):
            raise BuildError(f"unsupported input schema: {path}")
        if core:
            core_inputs[path] = document
        entries = document["entries"] if core else document
        seen = set()
        for entry in entries:
            if not isinstance(entry, dict) or not text(entry.get("candidate_id")):
                raise BuildError(f"entry lacks a candidate_id: {path}")
            key = entry["candidate_id"]
            if key in seen:
                raise BuildError(f"duplicate candidate_id within {path}: {key}")
            seen.add(key)
            input_count += 1
            if key in current:
                superseded.append({"candidate_id": key, "previous_input": current[key][1], "selected_input": path})
            current[key] = (entry, path, core)

    if time_inputs:
        if len(time_inputs) != 2:
            raise BuildError("invariant-time decisions and source packet must be supplied together")
        time_decisions, decisions_path = time_inputs["uscan_essential_time_batch_0_1"]
        time_packet, packet_path = time_inputs["uscan_time_source_packet_0_1"]
        # The original producer hashes encoded(plan['decisions']), not the
        # complete file; preserve that recorded canonicalization exactly.
        if time_packet.get("decisions_sha256") != digest(encoded(time_decisions["decisions"])):
            raise BuildError("invariant-time packet is bound to different decision bytes")

    mappings_by_key: dict[tuple, dict] = {}
    withheld = []
    for candidate_id, (entry, path, core) in sorted(current.items()):
        input_ref = {"path": path, "sha256": hashes[path]}
        refs = selected_witnesses(entry, core=core)
        invariant_refs = invariant_time_witnesses(entry, time_decisions, time_packet) if time_inputs else None
        if invariant_refs is not None:
            refs = invariant_refs
        target = text(entry.get("form"))
        target_poses = {"FUNCTION"} if invariant_refs is not None else normalized_pos(entry.get("pos"))
        reason = readiness_problem(entry)
        if not target:
            reason = reason or "target_form_missing"
        if not text(entry.get("english_definition")):
            reason = reason or "scoped_meaning_missing"
        if len(target_poses) != 1:
            reason = reason or "target_pos_not_typed"
        target_pos = next(iter(target_poses)) if len(target_poses) == 1 else None
        country_refs: dict[str | None, list[dict]] = defaultdict(list)
        for ref in refs:
            country_refs[ref["country"]].append(ref)
        for lang in LANGUAGES:
            candidates = country_refs[lang]
            if not candidates:
                withheld.append({"candidate_id": candidate_id, "source_language": lang,
                                 "source_text": None, "reason": reason or "no_selected_source_binding",
                                 "source_ref": None, "input_ref": input_ref})
            for ref in candidates:
                problem = reason
                surface, output = ref["surface"], target
                slot = "invariant_expression" if invariant_refs is not None else "citation"
                if ref["source"] not in SOURCE_NAMES:
                    problem = problem or "source_not_exportable"
                    # Restricted sources allow IDs/hashes, not even a copied
                    # source string in an exclusion report.
                    surface = None
                if not ref["source_sha256"] or not ref["sense_id"]:
                    problem = problem or "source_identity_missing"
                if not surface:
                    problem = problem or "selected_source_surface_missing"
                tag = ref["source_tag"]
                source_poses = normalized_pos(ref["raw_pos"])
                if tag:
                    # A selected morphology observation needs a selected meaning
                    # anchor for this exact country/sense and an explicit target
                    # cell. A regular-looking stem never supplies a missing cell.
                    anchors = [x for x in candidates if not x["source_tag"] and x["sense_id"] == ref["sense_id"]]
                    anchored = any(target_pos in normalized_pos(x["raw_pos"])
                                   and (not ref["lexeme_id"] or x["lexeme_id"] == ref["lexeme_id"])
                                   for x in anchors)
                    inflection = entry.get("project_inflection") or {}
                    if PRESENT_TAGS.get((lang, ref["source"])) != tag or not anchored:
                        problem = problem or "source_slot_not_supported"
                    elif target_pos != "VERB" or not text(inflection.get("present")):
                        problem = problem or "target_slot_not_selected"
                    else:
                        output, slot = text(inflection["present"]), "present"
                elif invariant_refs is not None:
                    pass  # Explicit whole-expression transfer, hash-checked above.
                elif target_pos not in source_poses:
                    problem = problem or ("source_pos_unknown" if not source_poses else "pos_transfer_not_supported")
                elif entry.get("grammatical_number") == "plural":
                    observed = entry.get("source_inflection") or {}
                    if (ref["inflected_surface"] and observed.get("attested_plural") == ref["inflected_surface"]
                            and observed.get("source_lemma") == ref["surface"]):
                        surface, slot = ref["inflected_surface"], "plural"
                    else:
                        problem = problem or "source_plural_slot_missing"
                elif target_pos == "VERB" and (entry.get("project_inflection") or {}).get("infinitive"):
                    if entry["project_inflection"]["infinitive"] != target:
                        problem = problem or "target_citation_slot_conflict"
                if problem:
                    withheld.append({"candidate_id": candidate_id, "source_language": lang,
                                     "source_text": surface, "reason": problem,
                                     "source_ref": {"source": ref["source"], "source_sha256": ref["source_sha256"],
                                                    "source_sense_id": ref["sense_id"], "record_sha256": ref["record_sha256"],
                                                    "selection_path": ref["selection_path"]},
                                     "input_ref": input_ref})
                    continue
                metadata = {
                    "country": lang, "source": ref["source"], "source_sha256": ref["source_sha256"],
                    "source_sense_id": ref["sense_id"], "source_lexeme_id": ref["lexeme_id"],
                    "record_sha256": ref["record_sha256"], "article_sha256": ref["article_sha256"],
                    "source_pos_raw": ref["raw_pos"], "source_tag": tag,
                    "evidence_class": ref["evidence_class"], "attests_project_form": False,
                    "selection_path": ref["selection_path"],
                }
                # Preserve distinct source senses even when their text and target
                # happen to coincide; these are not disambiguated translations.
                key = (candidate_id, lang, surface, output, slot, ref["sense_id"])
                if key not in mappings_by_key:
                    mappings_by_key[key] = {
                        "id": "translation_" + digest(encoded(key))[:24],
                        "source_language": lang, "source_text": surface, "target_text": output,
                        "candidate_id": candidate_id, "intent_id": intent_id(entry), "pos": target_pos,
                        "source_slot": slot, "target_slot": slot, "evidence_class": "model_proposed",
                        "kind": "phrase" if invariant_refs is not None else "lexical_candidate",
                        "meaning": text(entry.get("english_definition")),
                        "source_refs": [], "input_ref": input_ref,
                        "limitations": ["sense_in_context_not_disambiguated", "sentence_grammar_not_transferred"],
                    }
                    if invariant_refs is not None:
                        mappings_by_key[key]["supporting_input_refs"] = [
                            {"path": name, "sha256": hashes[name]} for name in (decisions_path, packet_path)]
                if metadata not in mappings_by_key[key]["source_refs"]:
                    mappings_by_key[key]["source_refs"].append(metadata)
        for ref in country_refs[None]:
            withheld.append({"candidate_id": candidate_id, "source_language": None,
                             "source_text": ref["surface"] if ref["source"] in SOURCE_NAMES else None,
                             "reason": "unsupported_source_language", "source_ref": None, "input_ref": input_ref})

    mappings = [mappings_by_key[key] for key in sorted(mappings_by_key)]
    role_summary = None
    if role_inputs:
        if set(role_inputs) != ROLE_SCHEMAS:
            raise BuildError("function declarations, target lookup and learner meaning overlay must be supplied together")
        role_mappings, role_withheld, role_summary = declared_role_mappings(role_inputs, current, hashes)
        mappings.extend(role_mappings)
        withheld.extend(role_withheld)
    native_summary = None
    sv_da_summary = None
    native_batches = []
    if native_input:
        native_batches.append(native_packet_mappings(*native_input, current, hashes, core_inputs))
        native_summary = native_batches[-1][2]
    if sv_da_input:
        native_batches.append(sv_da_packet_mappings(*sv_da_input, current, hashes))
        sv_da_summary = native_batches[-1][2]
    for native_mappings, native_withheld, _ in native_batches:
        by_id = {row["id"]: row for row in mappings}
        for row in native_mappings:
            if row["id"] not in by_id:
                mappings.append(row)
                by_id[row["id"]] = row
                continue
            existing = by_id[row["id"]]
            for field in ("source_refs", "supporting_input_refs"):
                for ref in row[field]:
                    if ref not in existing.setdefault(field, []):
                        existing[field].append(ref)
        withheld.extend(native_withheld)
    mappings.sort(key=lambda row: (row["candidate_id"], row["source_language"], row["source_text"], row["id"]))
    for mapping in mappings:
        mapping["source_refs"].sort(key=lambda ref: json.dumps(ref, sort_keys=True, ensure_ascii=False))
    # Retain every distinct rejected witness outcome, but collapse repeated raw
    # POS lines describing the same excluded source surface.
    withheld = sorted({encoded(row): row for row in withheld}.values(),
                      key=lambda row: (row["candidate_id"], row["source_language"] or "", row["source_text"] or "", row["reason"]))
    by_language = {lang: sum(m["source_language"] == lang for m in mappings) for lang in LANGUAGES}
    reason_counts = dict(sorted(Counter(row["reason"] for row in withheld).items()))
    result = {
        "schema": SCHEMA, "target_id": "project", "version": "0.1", "input_hashes": hashes,
        "input_order": [path for path, _ in inputs],
        "scope": "Selected source-bound lexical candidates from the starter core and retained successor overlays, explicitly selected invariant calendar expressions, and separately labeled existing operational function-role declarations; not the full current learner inventory or general sentence translation.",
        "function_role_adapter": role_summary,
        "native_morphology_adapter": native_summary,
        "sv_da_native_morphology_adapter": sv_da_summary,
        "capabilities": {"source_languages": list(LANGUAGES), "target_language": "project", "sentence_translation": False,
                         "automatic_sense_disambiguation": False, "automatic_inflection": False,
                         "comprehension_measured": False, "nynorsk_supported": False},
        "counts": {"input_rows": input_count + (role_summary["selected_scope_rows"] if role_summary else 0),
                   "lexical_input_rows": input_count, "function_role_input_rows": role_summary["selected_scope_rows"] if role_summary else 0,
                   "active_candidate_rows": len(set(current) | set(role_summary["selected_candidate_ids"] if role_summary else [])),
                   "superseded_rows": len(superseded), "mapped_candidate_rows": len({m["candidate_id"] for m in mappings}),
                   "mappings": len(mappings), "mappings_by_language": by_language,
                   "unique_source_surfaces_by_language": {lang: len({m["source_text"] for m in mappings if m["source_language"] == lang}) for lang in LANGUAGES},
                   "withheld_records": len(withheld)},
        "mappings": mappings,
        "gaps": {"reasons": reason_counts, "withheld": withheld, "superseded": superseded,
                 "unmeasured": {"sentence_accuracy": None, "population_comprehension": None, "general_vocabulary_coverage": None}},
    }
    if grammar_input:
        result["controlled_clauses"] = controlled_clause_metadata(*grammar_input, current, mappings, hashes)
    return result


def repository_bundle(root: Path = ROOT) -> dict:
    try:
        return build_bundle([(path, (root / path).read_bytes()) for path in INPUTS])
    except OSError as exc:
        raise BuildError(f"required decision snapshot unavailable: {exc}") from exc


def verify(path: Path, root: Path = ROOT) -> dict:
    bundle = repository_bundle(root)
    if not path.is_file() or path.read_bytes() != encoded(bundle):
        raise BuildError("translation asset differs from the exact deterministic replay")
    return bundle


def repository_native_packet(articles_path: Path, root: Path = ROOT) -> dict:
    try:
        raw = articles_path.read_bytes()
        if digest(raw) != NATIVE_ARTICLE_SHA256:
            raise BuildError("native morphology replay requires the pinned historical UiB article snapshot")
        return build_native_packet(CORE_PATH, (root / CORE_PATH).read_bytes(), raw)
    except OSError as exc:
        raise BuildError(f"native morphology replay input unavailable: {exc}") from exc


def verify_native_packet(path: Path, articles_path: Path, root: Path = ROOT) -> dict:
    packet = repository_native_packet(articles_path, root)
    if not path.is_file() or path.read_bytes() != encoded(packet):
        raise BuildError("native morphology packet differs from exact sourceful replay")
    return packet


def repository_sv_da_scope(root: Path = ROOT) -> list[dict]:
    """Replay the same latest-whole-record order used by the bundle."""
    current, hashes = {}, {}
    for path in LEXICAL_INPUTS:
        payload = (root / path).read_bytes()
        hashes[path] = digest(payload)
        document = json.loads(payload)
        core = isinstance(document, dict) and document.get("schema") == "uscan_learner_core_additions_0_2"
        if not core and not isinstance(document, list):
            raise BuildError(f"unsupported selected input schema: {path}")
        seen = set()
        for entry in document["entries"] if core else document:
            candidate = text(entry.get("candidate_id"))
            if not candidate or candidate in seen:
                raise BuildError(f"selected candidate missing or duplicated: {path}")
            seen.add(candidate)
            current[candidate] = (entry, path, core)
    return sv_da_native_scope(current, hashes)


def repository_sv_da_packet(source_dir: Path, root: Path = ROOT) -> dict:
    try:
        paths = {name: source_dir / spec["filename"] for name, spec in SV_DA_SOURCES.items()}
        return build_sv_da_packet(repository_sv_da_scope(root), paths)
    except (OSError, ValueError) as exc:
        raise BuildError(f"SV/DA native morphology replay: {exc}") from exc


def verify_sv_da_packet(path: Path, source_dir: Path, root: Path = ROOT) -> dict:
    packet = repository_sv_da_packet(source_dir, root)
    if not path.is_file() or path.read_bytes() != encoded(packet):
        raise BuildError("SV/DA native morphology packet differs from exact sourceful replay")
    return packet


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--verify", action="store_true")
    action.add_argument("--build-native-packet", action="store_true")
    action.add_argument("--verify-native-packet", action="store_true")
    action.add_argument("--build-native-sv-da-packet", action="store_true")
    action.add_argument("--verify-native-sv-da-packet", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / OUTPUT)
    parser.add_argument("--native-packet", type=Path, default=ROOT / NATIVE_PACKET)
    parser.add_argument("--native-articles", type=Path,
                        help="Pinned UiB article.json.gz for sourceful morphology extraction/replay only")
    parser.add_argument("--native-sv-da-packet", type=Path, default=ROOT / SV_DA_PACKET)
    parser.add_argument("--native-source-dir", type=Path,
                        help="Directory with pinned saldo.xml, saldom.xml, dannet-wn-lmf.xml.gz and cor.zip")
    args = parser.parse_args(argv)
    try:
        if args.build_native_sv_da_packet or args.verify_native_sv_da_packet:
            if args.native_source_dir is None:
                raise BuildError("SV/DA sourceful morphology actions require --native-source-dir PATH")
            packet = (verify_sv_da_packet(args.native_sv_da_packet, args.native_source_dir)
                      if args.verify_native_sv_da_packet else repository_sv_da_packet(args.native_source_dir))
            if args.build_native_sv_da_packet:
                args.native_sv_da_packet.parent.mkdir(parents=True, exist_ok=True)
                args.native_sv_da_packet.write_bytes(encoded(packet))
            print(("verified" if args.verify_native_sv_da_packet else "built") + " SV/DA native morphology packet: "
                  + json.dumps(packet["counts"], sort_keys=True))
            return 0
        if args.build_native_packet or args.verify_native_packet:
            if args.native_articles is None:
                raise BuildError("sourceful morphology actions require --native-articles PATH")
            packet = (verify_native_packet(args.native_packet, args.native_articles) if args.verify_native_packet
                      else repository_native_packet(args.native_articles))
            if args.build_native_packet:
                args.native_packet.parent.mkdir(parents=True, exist_ok=True)
                args.native_packet.write_bytes(encoded(packet))
            print(("verified" if args.verify_native_packet else "built") + " native morphology packet: "
                  + json.dumps(packet["counts"], sort_keys=True))
            return 0
        bundle = verify(args.output) if args.verify else repository_bundle()
        if args.build:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_bytes(encoded(bundle))
    except (BuildError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(("verified" if args.verify else "built") + " translation bundle: " + json.dumps(bundle["counts"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
