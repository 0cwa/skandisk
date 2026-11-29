#!/usr/bin/env python3
"""Replay typed Swedish/Danish forms for existing selected native senses.

This module observes source morphology. Target forms, meaning choices and
sentence frames are deliberately outside its contract. Portable validation
replays retained source fragments; a sourceful rebuild additionally verifies
the complete four pinned source files and the completeness of their lookup.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import copy
import gzip
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

SCHEMA = "uscan_translation_native_sv_da_0_1"
PACKET_PATH = "implementation/translation_native_sv_da_v11_0_1.json"
SOURCE_SPECS = {
    "saldo": {
        "source": "saldo", "source_id": "saldo", "language": "sv", "filename": "saldo.xml",
        "sha256": "141ea24b6d821e9fd5bd724a909db4c11684cb64c43fd8955ed9de09536d187a",
        "url": "https://svn.spraakbanken.gu.se/sb-arkiv/pub/lmf/saldo/saldo.xml",
        "license": "CC-BY-4.0", "attribution": "Språkbanken Text, University of Gothenburg: SALDO",
    },
    "saldo_morph": {
        "source": "saldo_morph", "source_id": "saldo_morph", "language": "sv", "filename": "saldom.xml",
        "sha256": "8e484c61722e6ac1b40812aa09d9bea56852c178a95754d7406e752943ea05b2",
        "url": "https://svn.spraakbanken.gu.se/sb-arkiv/pub/lmf/saldom/saldom.xml",
        "license": "CC-BY-4.0", "attribution": "Språkbanken Text, University of Gothenburg: SALDO morphology",
    },
    "dannet": {
        "source": "dannet", "source_id": "dannet_lmf", "language": "da", "filename": "dannet-wn-lmf.xml.gz",
        "sha256": "cfeba396eddb974991a2843a9f9223e89dbbf58efd1c5ad9f784a320aac2bab6",
        "url": "https://github.com/kuhumcst/DanNet/releases/download/v2026-08-21/dannet-wn-lmf.xml.gz",
        "license": "CC-BY-SA-4.0", "attribution": "DanNet, DSL and University of Copenhagen; Pedersen et al. (2009)",
    },
    "dannet_cor": {
        "source": "dannet_cor", "source_id": "dannet_cor", "language": "da", "filename": "cor.zip",
        "sha256": "f8ae11385bdb384490d03af004d3b5b721bffc21d9d71a3d0e4649170598c64f",
        "url": "https://github.com/kuhumcst/DanNet/releases/download/v2026-08-21/cor.zip",
        "license": "CC0-1.0", "attribution": "COR: Dansk Sprognævn; DanNet links: DSL and CST, University of Copenhagen",
    },
}
LIMITS = {
    "cross_country_equivalence": None, "frame_eligibility": None,
    "source_morphology_attests_project_form": False, "target_forms_selected": False,
    "portable_validation_proves_complete_source_lookup": False,
}
SLOTS = {
    "sv": {"pres ind aktiv": "present", "pret ind aktiv": "past"},
    "da": {"vb.præs.akt": "present", "vb.præt.akt": "past"},
}
SELECTION_KEYS = {
    "scope_id", "candidate_id", "source_language", "selected_entry_sha256",
    "selected_input_ref", "selected_source_ref",
}
HASH = re.compile(r"^[0-9a-f]{64}$")
FRAGMENT_CANONICALIZATION = "ElementTree UTF-8 LexicalEntry serialization; exact UTF-8 COR physical lines/blocks, excluding blank separator lines"


def encoded(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _same_json(left: object, right: object) -> bool:
    """Keep JSON boolean, integer and floating-point evidence types distinct."""
    return encoded(left) == encoded(right)


def _valid_hash(value: object) -> bool:
    return isinstance(value, str) and HASH.fullmatch(value) is not None


def _valid_text(value: object) -> bool:
    return (isinstance(value, str) and bool(value.strip())
            and value == unicodedata.normalize("NFC", value)
            and not any(unicodedata.category(char) == "Cc" for char in value))


def make_scope_id(candidate_id: str, selected_source_ref: dict) -> str:
    ref = selected_source_ref
    key = [candidate_id, ref.get("country"), ref.get("source"), ref.get("sense_id"),
           ref.get("lexeme_id"), ref.get("surface")]
    return "native_sv_da_" + digest(encoded(key))[:24]


def _scope_rows(scope: list[dict]) -> list[dict]:
    if not isinstance(scope, list):
        raise ValueError("SV/DA morphology scope must be a list")
    seen = set()
    for row in scope:
        if not isinstance(row, dict) or set(row) != SELECTION_KEYS:
            raise ValueError("SV/DA morphology scope fields differ")
        ref, input_ref = row["selected_source_ref"], row["selected_input_ref"]
        if (not isinstance(ref, dict) or not isinstance(input_ref, dict)
                or set(input_ref) != {"path", "sha256"}
                or not _valid_text(input_ref["path"])
                or not _valid_hash(input_ref["sha256"])
                or not _valid_hash(row["selected_entry_sha256"])
                or not _valid_text(row["candidate_id"])
                or row["source_language"] not in SLOTS
                or ref.get("country") != row["source_language"]
                or ref.get("source_tag") is not None
                or row["scope_id"] != make_scope_id(row["candidate_id"], ref)
                or row["scope_id"] in seen):
            raise ValueError("SV/DA morphology selected identity is invalid or duplicated")
        seen.add(row["scope_id"])
    return sorted(copy.deepcopy(scope), key=lambda row: row["scope_id"])


def _selection_hold(row: dict) -> str | None:
    ref = row["selected_source_ref"]
    expected = "saldo" if row["source_language"] == "sv" else "dannet"
    raw_pos = ref.get("raw_pos")
    poses = raw_pos if isinstance(raw_pos, list) else [raw_pos]
    if (ref.get("source") != expected or not poses
            or any(str(pos).casefold() not in {"vb", "v", "verb"} for pos in poses)
            or any(not _valid_text(ref.get(key)) for key in ("sense_id", "lexeme_id", "surface"))):
        return "selected_native_identity_incomplete"
    if ref.get("source_sha256") != SOURCE_SPECS[expected]["sha256"]:
        return "selected_native_snapshot_not_supported"
    return None


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _features(node: ET.Element) -> dict[str, str]:
    result = {}
    for child in node:
        if _local(child.tag) == "feat" and child.get("att"):
            key = child.get("att")
            # SALDO permits repeated multivalued features such as inherent.
            # Only the identity/slot fields consumed here must be singular.
            if key in result and key in {"lemgram", "writtenForm", "partOfSpeech", "paradigm", "msd"}:
                raise ValueError("native XML repeats a feature key")
            result[key] = child.get("val")
    return result


def _representations(node: ET.Element) -> list[ET.Element]:
    return [rep for lemma in node if _local(lemma.tag) == "Lemma"
            for rep in lemma if _local(rep.tag) == "FormRepresentation"]


def _tuple(rep: ET.Element) -> tuple[str, str, str, str]:
    f = _features(rep)
    return tuple(f.get(key, "") for key in ("lemgram", "writtenForm", "partOfSpeech", "paradigm"))


def _xml_record(node: ET.Element, ordinal: int) -> dict:
    raw = ET.tostring(node, encoding="utf-8")
    return {"entry_ordinal_1based": ordinal, "xml": raw.decode("utf-8"), "record_sha256": digest(raw)}


def _xml_node(record: dict) -> ET.Element:
    if (not isinstance(record, dict)
            or set(record) != {"entry_ordinal_1based", "xml", "record_sha256"}
            or type(record["entry_ordinal_1based"]) is not int or record["entry_ordinal_1based"] < 1
            or not isinstance(record["xml"], str)
            or record["record_sha256"] != digest(record["xml"].encode("utf-8"))):
        raise ValueError("native XML fragment or physical locator is unbound")
    try:
        node = ET.fromstring(record["xml"])
    except ET.ParseError as exc:
        raise ValueError("native XML fragment is malformed") from exc
    if _local(node.tag) != "LexicalEntry":
        raise ValueError("native XML fragment is not a lexical entry")
    return node


def _text_record(text: str, ordinal: int) -> dict:
    return {"line_ordinal_1based": ordinal, "text": text, "record_sha256": digest(text.encode("utf-8"))}


def _record_text(record: dict) -> str:
    if (not isinstance(record, dict)
            or set(record) != {"line_ordinal_1based", "text", "record_sha256"}
            or type(record["line_ordinal_1based"]) is not int or record["line_ordinal_1based"] < 1
            or not isinstance(record["text"], str)
            or record["record_sha256"] != digest(record["text"].encode("utf-8"))):
        raise ValueError("native Turtle fragment or physical locator is unbound")
    return record["text"]


def _scan_xml(path: Path, wanted: set, kind: str) -> dict[object, list[dict]]:
    found = defaultdict(list)
    stream = gzip.open(path, "rb") if kind == "dannet" else path.open("rb")
    with stream:
        ordinal = 0
        for _, node in ET.iterparse(stream, events=("end",)):
            if _local(node.tag) != "LexicalEntry":
                continue
            ordinal += 1
            if kind == "saldo":
                keys = {sense.get("id") for sense in node if _local(sense.tag) == "Sense"} & wanted
            elif kind == "saldo_morph":
                keys = {_tuple(rep) for rep in _representations(node)} & wanted
            else:
                keys = {node.get("id")} & wanted
            if keys:
                record = _xml_record(node, ordinal)
                for key in keys:
                    found[key].append(record)
            node.clear()
    return found


def _scan_cor(path: Path, wanted: set[str]) -> tuple[dict, dict, dict]:
    links, lexemes, forms = defaultdict(list), defaultdict(list), defaultdict(list)
    with zipfile.ZipFile(path) as archive:
        if archive.namelist().count("cor.ttl") != 1:
            raise ValueError("COR archive must contain exactly one cor.ttl")
        with archive.open("cor.ttl") as stream:
            for ordinal, raw in enumerate(stream, 1):
                line = raw.decode("utf-8")
                match = re.fullmatch(r"dn:(word-[\w-]+)\s+owl:sameAs\s+cor:(COR\.[\w.]+)\s+\.\s*", line)
                if match and match[1] in wanted:
                    links[match[1]].append(_text_record(line, ordinal))
        roots = {re.search(r"cor:(COR\.[\w.]+)", item["text"])[1]
                 for records in links.values() for item in records}
        with archive.open("cor.ttl") as stream:
            block, start = [], 1

            def consume() -> None:
                text = "".join(block)
                match = re.match(r"cor:(COR\.[\w.]+)\s+", text)
                if not match:
                    return
                sid = match[1]
                if sid in roots:
                    lexemes[sid].append(_text_record(text, start))
                elif sid.rsplit(".", 1)[0] in roots:
                    forms[sid].append(_text_record(text, start))

            for ordinal, raw in enumerate(stream, 1):
                line = raw.decode("utf-8")
                if line.strip():
                    if not block:
                        start = ordinal
                    block.append(line)
                elif block:
                    consume()
                    block = []
            if block:
                consume()
    return links, lexemes, forms


def _turtle_objects(block: str, predicate: str, prefix: str) -> list[str]:
    matches = re.findall(rf"(?:^|[;\n])\s*{re.escape(predicate)}\s+([^;]+)", block)
    return [item for match in matches for item in re.findall(rf"{re.escape(prefix)}:([\w.-]+)", match)]


def _turtle_literals(block: str, predicate: str) -> list[str]:
    statements = re.findall(rf"(?:^|[;\n])\s*{re.escape(predicate)}\s+([^;]+)", block)
    return [json.loads('"' + value + '"') for statement in statements
            for value in re.findall(r'"((?:\\.|[^"\\])*)"@da', statement)]


def _cor_form(record: dict, expected_id: str) -> list[tuple[str, str]]:
    block = _record_text(record)
    if not re.match(rf"cor:{re.escape(expected_id)}\s+", block) or "ontolex:Form" not in block:
        raise ValueError("COR form record identity differs")
    written = _turtle_literals(block, "ontolex:writtenRep")
    labels = _turtle_literals(block, "rdfs:label")
    pairs = []
    for label in labels:
        match = re.fullmatch(r'"(.+)"-form \(([^)]+)\)', label)
        if not match:
            raise ValueError("COR form label does not bind a literal to a typed slot")
        pairs.append((match[1], match[2]))
    if (not written or not pairs or len(written) != len(set(written))
            or len(pairs) != len(set(pairs)) or {pair[0] for pair in pairs} != set(written)):
        raise ValueError("COR written-form alternatives and typed labels differ")
    # Several spellings can share one COR form ID. Preserve each label/literal
    # pair; taking the first writtenRep would silently discard native variants.
    return sorted(pairs)


def _finish(row: dict, records: dict, observations: list[dict], outside: Counter,
            hold: str | None = None) -> dict:
    grouped = defaultdict(list)
    for observed in observations:
        key = (SLOTS[row["source_language"]][observed["source_tag"]], observed.pop("source_text"))
        grouped[key].append(observed)
    forms = [{"slot": slot, "source_text": surface,
              "native_records": sorted(items, key=lambda item: encoded(item))}
             for (slot, surface), items in sorted(grouped.items())]
    return {**copy.deepcopy(row), "source_records": copy.deepcopy(records), "forms": forms,
            "hold_reason": hold, "missing_slots": sorted({"present", "past"} - {form["slot"] for form in forms}),
            "outside_scope": dict(sorted(outside.items()))}


def _project_sv(row: dict, records: dict) -> dict:
    ref = row["selected_source_ref"]
    if set(records) != {"semantic", "morphology"}:
        raise ValueError("Swedish native fragment fields differ")
    semantic = [(_xml_node(record), record) for record in records["semantic"]]
    if len(semantic) != 1:
        return _finish(row, records, [], Counter(), "native_semantic_record_missing" if not semantic else "native_semantic_record_ambiguous")
    node, selected = semantic[0]
    senses = [sense.get("id") for sense in node if _local(sense.tag) == "Sense"]
    tuples = {_tuple(rep) for rep in _representations(node)
              if _tuple(rep)[:3] == (ref["lexeme_id"], ref["surface"], "vb")}
    if senses != [ref["sense_id"]] or not tuples:
        return _finish(row, records, [], Counter(), "native_semantic_lemma_or_sense_mismatch")
    if not records["morphology"]:
        return _finish(row, records, [], Counter(), "native_morphology_missing")
    observations, outside, located = [], Counter(), set()
    for record in records["morphology"]:
        morph = _xml_node(record)
        representations = _representations(morph)
        matched = [(i, rep) for i, rep in enumerate(representations) if _tuple(rep) in tuples]
        if not matched:
            raise ValueError("SALDO morphology fragment does not match the exact selected tuple")
        words = [word for word in morph if _local(word.tag) == "WordForm"]
        for rep_index, rep in matched:
            for word_index, word in enumerate(words):
                fields = _features(word)
                surface, tag = fields.get("writtenForm"), fields.get("msd", "")
                if tag not in SLOTS["sv"] or not _valid_text(surface):
                    outside[tag or "untagged"] += 1
                    continue
                pointer = f"/LexicalEntry/{record['entry_ordinal_1based']}/FormRepresentation/{rep_index}/WordForm/{word_index}"
                if pointer in located:
                    raise ValueError("SALDO morphology repeats a physical source observation")
                located.add(pointer)
                observations.append({
                    "source_text": surface, "source": "saldo_morph", "source_sha256": SOURCE_SPECS["saldo_morph"]["sha256"],
                    "source_sense_id": ref["sense_id"], "source_lexeme_id": ref["lexeme_id"],
                    "source_pos_raw": "vb", "source_tag": tag, "native_tags": tag.split(),
                    "record_sha256": digest(ET.tostring(word, encoding="utf-8")), "source_pointer": pointer,
                    "semantic_record_sha256": selected["record_sha256"],
                    "morphology_entry_sha256": record["record_sha256"],
                    "morphology_lemma_sha256": digest(ET.tostring(rep, encoding="utf-8")),
                    "source_tuple": list(_tuple(rep)), "identity_bridge": "exact_selected_sense_lemma_pos_paradigm",
                    "evidence_class": "source_attested", "attests_project_form": False,
                })
    return _finish(row, records, observations, outside,
                   None if observations else "native_active_finite_slots_missing")


def _project_da(row: dict, records: dict) -> dict:
    ref = row["selected_source_ref"]
    if set(records) != {"semantic", "cor_links", "cor_lexemes", "cor_forms"}:
        raise ValueError("Danish native fragment fields differ")
    semantic = [(_xml_node(record), record) for record in records["semantic"]]
    if len(semantic) != 1:
        return _finish(row, records, [], Counter(), "native_semantic_record_missing" if not semantic else "native_semantic_record_ambiguous")
    node, selected = semantic[0]
    lemmas = [lemma for lemma in node if _local(lemma.tag) == "Lemma"]
    senses = [sense.get("id") for sense in node if _local(sense.tag) == "Sense"]
    if (node.get("id") != ref["lexeme_id"] or len(lemmas) != 1
            or lemmas[0].get("writtenForm") != ref["surface"] or lemmas[0].get("partOfSpeech") != "v"
            or senses.count(ref["sense_id"]) != 1):
        return _finish(row, records, [], Counter(), "native_semantic_lemma_or_sense_mismatch")
    links = []
    for record in records["cor_links"]:
        line = _record_text(record)
        match = re.fullmatch(rf"dn:{re.escape(ref['lexeme_id'])}\s+owl:sameAs\s+cor:(COR\.[\w.]+)\s+\.\s*", line)
        if not match:
            raise ValueError("DanNet/COR bridge is not bound to the selected word")
        links.append(match[1])
    if len(links) != 1:
        return _finish(row, records, [], Counter(), "native_cor_bridge_missing" if not links else "native_cor_bridge_ambiguous")
    root = links[0]
    if len(records["cor_lexemes"]) != 1:
        return _finish(row, records, [], Counter(), "native_cor_lexeme_missing" if not records["cor_lexemes"] else "native_cor_lexeme_ambiguous")
    root_record = records["cor_lexemes"][0]
    block = _record_text(root_record)
    if (not re.match(rf"cor:{re.escape(root)}\s+", block) or "ontolex:Word" not in block
            or _turtle_objects(block, "lexinfo:partOfSpeech", "lexinfo") != ["verb"]
            or ref["lexeme_id"] not in _turtle_objects(block, "owl:sameAs", "dn")
            or ref["sense_id"] not in _turtle_objects(block, "ontolex:sense", "dn")):
        return _finish(row, records, [], Counter(), "native_cor_lexeme_or_sense_mismatch")
    canonical = _turtle_objects(block, "ontolex:canonicalForm", "cor")
    owned = canonical + _turtle_objects(block, "ontolex:otherForm", "cor")
    if len(canonical) != 1 or len(owned) != len(set(owned)):
        return _finish(row, records, [], Counter(), "native_cor_owned_forms_ambiguous")
    by_id = defaultdict(list)
    for record in records["cor_forms"]:
        form_block = _record_text(record)
        match = re.match(r"cor:(COR\.[\w.]+)\s+", form_block)
        if not match or match[1] not in owned:
            raise ValueError("COR form is not explicitly owned by the selected lexical root")
        by_id[match[1]].append(record)
    if any(len(by_id[form_id]) != 1 for form_id in owned):
        return _finish(row, records, [], Counter(), "native_cor_owned_form_missing_or_ambiguous")
    lemma_forms = _cor_form(by_id[canonical[0]][0], canonical[0])
    if (ref["surface"], "vb.inf.akt") not in lemma_forms or any(tag != "vb.inf.akt" for _, tag in lemma_forms):
        return _finish(row, records, [], Counter(), "native_cor_citation_identity_mismatch")
    observations, outside = [], Counter()
    for form_id in sorted(owned):
        record = by_id[form_id][0]
        for surface, tag in _cor_form(record, form_id):
            if tag not in SLOTS["da"] or not _valid_text(surface):
                outside[tag or "untagged"] += 1
                continue
            observations.append({
                "source_text": surface, "source": "dannet_cor", "source_sha256": SOURCE_SPECS["dannet_cor"]["sha256"],
                "source_sense_id": ref["sense_id"], "source_lexeme_id": ref["lexeme_id"],
                "source_pos_raw": "verb", "source_tag": tag, "native_tags": tag.split("."),
                "record_sha256": record["record_sha256"], "source_pointer": "cor.ttl#" + form_id,
                "source_record_id": form_id, "cor_lexeme_id": root,
                "semantic_record_sha256": selected["record_sha256"],
                "cor_lexeme_record_sha256": root_record["record_sha256"],
                "cor_link_record_sha256": records["cor_links"][0]["record_sha256"],
                "identity_bridge": "exact_selected_dannet_sense_and_owned_cor_form",
                "evidence_class": "source_attested", "attests_project_form": False,
            })
    return _finish(row, records, observations, outside,
                   None if observations else "native_active_finite_slots_missing")


def _project(row: dict, records: dict) -> dict:
    if not isinstance(records, dict):
        raise ValueError("native source fragments must be an object")
    hold = _selection_hold(row)
    if hold:
        if records:
            raise ValueError("an unbound selection cannot carry native morphology records")
        return _finish(row, {}, [], Counter(), hold)
    expected = ({"semantic", "morphology"} if row["source_language"] == "sv"
                else {"semantic", "cor_links", "cor_lexemes", "cor_forms"})
    if set(records) != expected or any(not isinstance(value, list) for value in records.values()):
        raise ValueError("native source fragment collections differ")
    return _project_sv(row, records) if row["source_language"] == "sv" else _project_da(row, records)


def _counts(entries: list[dict]) -> dict:
    return {
        "selected_source_rows": len(entries),
        "selected_source_rows_by_language": {lang: sum(row["source_language"] == lang for row in entries) for lang in SLOTS},
        "observed_source_rows": sum(bool(row["forms"]) for row in entries),
        "unique_typed_forms": sum(len(row["forms"]) for row in entries),
        "typed_forms_by_language": {lang: sum(len(row["forms"]) for row in entries if row["source_language"] == lang) for lang in SLOTS},
        "source_slot_observations": sum(len(form["native_records"]) for row in entries for form in row["forms"]),
        "source_hold_rows": sum(row["hold_reason"] is not None for row in entries),
        "source_holds_by_reason": dict(sorted(Counter(row["hold_reason"] for row in entries if row["hold_reason"]).items())),
    }


def build_packet(scope: list[dict], source_paths: dict[str, Path]) -> dict:
    """Read complete pinned snapshots and retain every supported observation."""
    rows = _scope_rows(scope)
    if set(source_paths) != set(SOURCE_SPECS):
        raise ValueError("SV/DA native replay requires all four declared source paths")
    paths = {key: Path(path) for key, path in source_paths.items()}
    for key, path in paths.items():
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != SOURCE_SPECS[key]["sha256"]:
            raise ValueError(f"SV/DA native source SHA256 differs: {key}")
    eligible = [row for row in rows if _selection_hold(row) is None]
    sv = [row for row in eligible if row["source_language"] == "sv"]
    da = [row for row in eligible if row["source_language"] == "da"]
    saldo = _scan_xml(paths["saldo"], {row["selected_source_ref"]["sense_id"] for row in sv}, "saldo")
    wanted_tuples = set()
    for row in sv:
        ref = row["selected_source_ref"]
        for record in saldo[ref["sense_id"]]:
            wanted_tuples.update(_tuple(rep) for rep in _representations(_xml_node(record))
                                 if _tuple(rep)[:3] == (ref["lexeme_id"], ref["surface"], "vb"))
    saldom = _scan_xml(paths["saldo_morph"], wanted_tuples, "saldo_morph")
    da_ids = {row["selected_source_ref"]["lexeme_id"] for row in da}
    dannet = _scan_xml(paths["dannet"], da_ids, "dannet")
    links, lexemes, cor_forms = _scan_cor(paths["dannet_cor"], da_ids)
    entries = []
    for row in rows:
        ref = row["selected_source_ref"]
        if _selection_hold(row):
            records = {}
        elif row["source_language"] == "sv":
            semantic = saldo[ref["sense_id"]]
            tuples = {_tuple(rep) for record in semantic for rep in _representations(_xml_node(record))
                      if _tuple(rep)[:3] == (ref["lexeme_id"], ref["surface"], "vb")}
            morphology = {encoded(record): record for key in tuples for record in saldom[key]}
            records = {"semantic": semantic, "morphology": sorted(morphology.values(), key=lambda record: record["entry_ordinal_1based"])}
        else:
            word_links = links[ref["lexeme_id"]]
            roots = {re.search(r"cor:(COR\.[\w.]+)", record["text"])[1] for record in word_links}
            root_records = [record for root in sorted(roots) for record in lexemes[root]]
            owned = {form_id for record in root_records for predicate in ("ontolex:canonicalForm", "ontolex:otherForm")
                     for form_id in _turtle_objects(record["text"], predicate, "cor")}
            records = {"semantic": dannet[ref["lexeme_id"]], "cor_links": word_links,
                       "cor_lexemes": root_records, "cor_forms": [record for form_id in sorted(owned) for record in cor_forms[form_id]]}
        entries.append(_project(row, records))
    packet = {
        "schema": SCHEMA, "evidence_class": "source_attested", "scope_sha256": digest(encoded(rows)),
        "sources": copy.deepcopy(SOURCE_SPECS), "limits": copy.deepcopy(LIMITS),
        "source_fragment_canonicalization": FRAGMENT_CANONICALIZATION,
        "entries": entries, "counts": _counts(entries),
    }
    validate_packet(packet, rows)
    return packet


def validate_packet(packet: dict, scope: list[dict]) -> list[dict]:
    """Reparse portable records without claiming completeness of raw lookup."""
    rows = _scope_rows(scope)
    if (not isinstance(packet, dict)
            or set(packet) != {"schema", "evidence_class", "scope_sha256", "sources", "limits",
                              "source_fragment_canonicalization", "entries", "counts"}
            or packet.get("schema") != SCHEMA
            or packet.get("evidence_class") != "source_attested"
            or not _same_json(packet.get("sources"), SOURCE_SPECS)
            or not _same_json(packet.get("limits"), LIMITS)
            or packet.get("source_fragment_canonicalization") != FRAGMENT_CANONICALIZATION
            or packet.get("scope_sha256") != digest(encoded(rows))
            or not isinstance(packet.get("entries"), list) or len(packet["entries"]) != len(rows)):
        raise ValueError("SV/DA native packet source, scope or evidence contract differs")
    for selected, entry in zip(rows, packet["entries"]):
        if (not isinstance(entry, dict)
                or not _same_json({key: entry.get(key) for key in SELECTION_KEYS}, selected)):
            raise ValueError("SV/DA native packet selected entry or input bytes differ")
        records = entry.get("source_records")
        if not isinstance(records, dict) or not _same_json(_project(selected, records), entry):
            raise ValueError("SV/DA native packet typed observations differ from its source fragments")
    if not _same_json(packet.get("counts"), _counts(packet["entries"])):
        raise ValueError("SV/DA native packet counters differ from its observations")
    return copy.deepcopy(packet["entries"])
