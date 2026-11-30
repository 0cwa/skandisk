#!/usr/bin/env python3
"""Project an explicit public learner bundle into the site curriculum shape."""
import re
from urllib.parse import unquote, urlsplit


DOWNLOAD_KEYS = frozenset({
    "fresh_apkg", "upgrade_apkg", "frequency_preview_upgrade_apkg",
    "tsv", "readme", "manifest", "attribution",
})
PUBLIC_PROGRESS_KEY = "uscan-historical-v1-learning-v1"
COUNT_FIELDS = frozenset({"total", "translated", "unresolved", "missing", "audio", "project_ipa"})
ENTRY_SCALAR_FIELDS = frozenset({
    "candidate_id", "form", "pos", "english_gloss", "english_definition", "english_status",
    "learner_eligible", "text_preview_eligible", "held_status", "eligibility_status", "anki_export_ready",
    "semantic_evidence_class", "form_evidence_class", "inflection_evidence_class", "evidence_class",
    "semantic_verification", "human_reviewed", "listener_measured", "verified_ipa",
    "pronunciation_status", "ipa_proposal", "learning_tier", "example", "example_translation",
    "example_evidence_class",
    "selected_sense_sv", "selected_sense_da", "selected_sense_nb", "gender", "grammatical_number",
    "inflection_class", "countability", "learning_sequence", "sequence", "stream", "project_ipa", "audio_filename",
    "uncertainty_note", "legacy_candidate_id", "inventory_reference_id", "supersedes_candidate_id",
    "meaning_identity_changed",
})
ENTRY_LIST_FIELDS = frozenset({"evidence_refs", "prerequisite_lessons"})
REFERENCE_FIELDS = frozenset({
    "country", "language", "source", "source_id", "sense_id", "reference_id", "native_id",
    "resource_id", "source_snapshot_sha256", "relation", "selection_status", "evidence_class",
    "attests_project_form",
})
REFERENCE_ID = re.compile(r"(?:sense-\d+|bmdef:\d+(?::\d+)?|[\w'-]+\.\.\d+)$", re.I)
SHA256 = re.compile(r"[a-f0-9]{64}$", re.I)
REFERENCE_RELATIONS = frozenset({"selected", "alternative", "supports", "related", "unresolved",
                                  "model_proposed_replacement", "same_sense", "not_same_sense"})
REFERENCE_STATUSES = frozenset({"selected", "alternative", "not_selected", "unresolved", "not_applicable",
                                 "model_proposed"})
EVIDENCE_CLASSES = frozenset({"source_attested", "model_proposed", "rule_derived", "machine_proposed",
                              "unverified", "not_evaluated", "not_supplied", "selected_unverified"})
READINESS_AREAS = frozenset({"meaning", "written_form", "inflection", "pronunciation", "audio", "examples"})
READINESS_STATUSES = frozenset({
    "adopted_intent", "citation_target_selected_unverified", "invariant_expression", "machine_recommended",
    "model_composed", "model_proposed", "model_recommended", "not_assessed", "not_evaluated", "not_supplied",
    "recommended", "selected", "usable",
})
PRONUNCIATION_STATUSES = frozenset({
    "citation_target_selected_unverified", "not_assessed", "not_evaluated", "synthetic_approximation_unverified",
})
PUBLIC_CAUTION_REPLACEMENTS = {
    "heldout_frozen_pronunciation_calibration_transfer": "pronunciation evidence is limited",
    "native_synonym_heldout_frozen_calibration_transfer": "native synonym evidence is limited",
}
APPROVED_SOURCES = frozenset({"SALDO", "DanNet", "COR", "Bokmålsordboka", "NB Uttale", "WordNet–SALDO", "Apertium"})
ALIAS_FIELDS = frozenset({"form", "label", "searchable"})
COUNTRIES = frozenset({"sv", "da", "nb", "no"})
INFLECTIONS = frozenset({
    "infinitive", "present", "past", "common", "neuter", "plural", "comparative", "superlative",
    "indefinite_singular", "definite_singular", "indefinite_plural", "definite_plural",
})
HELDOUT_CAUTION = re.compile(r"held.?out|calibration|proxy.?score|collision.?event|audit|decision.?batch", re.I)


def _artifact_path(value):
    if not isinstance(value, str) or not value.startswith("./downloads/"):
        raise ValueError("artifact paths must be relative to ./downloads/")
    if any(marker in value.lower() for marker in ("%2e", "%2f", "%5c")):
        raise ValueError("encoded path separators and dots are not allowed")
    if "\\" in value or "?" in value or "#" in value:
        raise ValueError("artifact paths cannot contain backslashes, queries, or fragments")
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
        raise ValueError("artifact paths must stay on this site")
    segments = unquote(parsed.path).split("/")
    if any(segment in ("", ".", "..") for segment in segments[2:]):
        raise ValueError("artifact paths cannot traverse directories")
    return value


def _reject_local_provenance(value):
    if isinstance(value, str) and re.search(r"(?:^|[\s\"'(])(?:/home/|/var/home/|~/agent-scratch/|[^\s\"']*agent-scratch/)", value):
        raise ValueError("curriculum contains a local or scratch provenance path")
    if isinstance(value, dict):
        for child in value.values():
            _reject_local_provenance(child)
    elif isinstance(value, list):
        for child in value:
            _reject_local_provenance(child)


def _reference(value):
    if isinstance(value, str):
        return value if REFERENCE_ID.fullmatch(value) else None
    if isinstance(value, dict):
        result = {}
        for key, child in value.items():
            if key not in REFERENCE_FIELDS:
                continue
            if key == "attests_project_form" and child is False:
                result[key] = False
                continue
            if not isinstance(child, str):
                continue
            if key in {"country", "language"} and child in COUNTRIES:
                result[key] = child
            elif key == "source" and child in APPROVED_SOURCES:
                result[key] = child
            elif key == "source_snapshot_sha256" and SHA256.fullmatch(child):
                result[key] = child.lower()
            elif key == "relation" and child in REFERENCE_RELATIONS:
                result[key] = child
            elif key == "selection_status" and child in REFERENCE_STATUSES:
                result[key] = child
            elif key == "evidence_class" and child in EVIDENCE_CLASSES:
                result[key] = child
            elif key == "attests_project_form" and child == "false":
                result[key] = False
            elif key.endswith("_id") or key in {"sense_id", "reference_id", "native_id"}:
                if REFERENCE_ID.fullmatch(child):
                    result[key] = child
        return result if any(key in result for key in {"source", "source_id", "sense_id", "reference_id", "native_id", "resource_id"}) else None
    return None


def _entry(source, available_audio_assets):
    if not isinstance(source, dict):
        raise ValueError("curriculum entries must be objects")
    result = {key: value for key, value in source.items()
              if key in ENTRY_SCALAR_FIELDS and isinstance(value, (str, int, float, bool))}
    if not isinstance(result.get("candidate_id"), str) or not isinstance(result.get("form"), str):
        raise ValueError("each public entry needs a candidate ID and form")
    for key in ENTRY_LIST_FIELDS:
        values = source.get(key)
        if isinstance(values, list):
            kept = [_reference(item) for item in values]
            result[key] = [item for item in kept if item is not None and item]
    for key in ("selected_sense_sv", "selected_sense_da", "selected_sense_nb"):
        value = result.get(key)
        if isinstance(value, str) and value and not REFERENCE_ID.fullmatch(value):
            result.pop(key, None)
    senses = source.get("historical_selected_senses")
    if isinstance(senses, dict):
        result["historical_selected_senses"] = {country: value for country, value in senses.items()
                                                if country in COUNTRIES and isinstance(value, str)
                                                and REFERENCE_ID.fullmatch(value)}
    readiness = source.get("successor_readiness")
    if readiness is None and "successor_readiness" in source:
        result["successor_readiness"] = None
    elif isinstance(readiness, dict):
        result["successor_readiness"] = {}
        for area, pair in readiness.items():
            if not isinstance(pair, dict):
                continue
            projected_pair = {key: value for key, value in pair.items()
                              if key in {"status", "evidence_class"}
                              and (value is None or isinstance(value, (str, bool)))
                              and (key != "status" or value is None or value in READINESS_STATUSES)
                              and (key != "evidence_class" or value is None or value in EVIDENCE_CLASSES)}
            if area in READINESS_AREAS and projected_pair:
                result["successor_readiness"][area] = projected_pair
    country_support = source.get("country_support")
    if isinstance(country_support, dict):
        result["country_support"] = {country: value for country, value in country_support.items()
                                      if country in COUNTRIES and isinstance(value, str)}
    aliases = source.get("form_aliases")
    if isinstance(aliases, list):
        result["form_aliases"] = [{key: value for key, value in alias.items() if key in ALIAS_FIELDS
                                   and isinstance(value, (str, bool))}
                                  for alias in aliases if isinstance(alias, dict)
                                  and isinstance(alias.get("form"), str)]
    inflection = source.get("project_inflection")
    if isinstance(inflection, dict):
        result["project_inflection"] = {key: value for key, value in inflection.items()
                                        if key in INFLECTIONS and isinstance(value, str)}
    audio = result.get("audio_filename")
    if isinstance(audio, str) and (audio not in available_audio_assets
                                   or "/" in audio or "\\" in audio or audio in {".", ".."}):
        result.pop("audio_filename", None)
    audio_url = source.get("audio_url")
    if isinstance(audio_url, str) and audio_url.startswith("./media/"):
        filename = audio_url.removeprefix("./media/")
        if filename in available_audio_assets and "/" not in filename and "\\" not in filename:
            result["audio_url"] = audio_url
    cautions = source.get("cautions")
    if isinstance(cautions, str):
        raw_cautions = [item.strip() for item in re.split(r"[;|]", cautions) if item.strip()]
    elif isinstance(cautions, list):
        raw_cautions = [item.strip() for item in cautions if isinstance(item, str) and item.strip()]
    else:
        raw_cautions = []
    public_cautions = []
    for item in raw_cautions:
        replacement = PUBLIC_CAUTION_REPLACEMENTS.get(item)
        if replacement:
            public_cautions.append(replacement)
        elif not HELDOUT_CAUTION.search(item):
            public_cautions.append(item)
    if raw_cautions:
        result["cautions"] = public_cautions
    pronunciation_status = result.get("pronunciation_status")
    if isinstance(pronunciation_status, str) and pronunciation_status not in PRONUNCIATION_STATUSES:
        result.pop("pronunciation_status", None)
    for key in ("semantic_evidence_class", "form_evidence_class", "inflection_evidence_class", "evidence_class"):
        value = result.get(key)
        if value is not None and value not in EVIDENCE_CLASSES:
            result.pop(key, None)
    example_class = result.get("example_evidence_class")
    if example_class not in EVIDENCE_CLASSES:
        result.pop("example", None)
        result.pop("example_translation", None)
        result.pop("example_evidence_class", None)
    if "example" in result and not result.get("example_evidence_class"):
        result.pop("example", None)
        result.pop("example_translation", None)
    return result


def project_curriculum(source, *, metadata, downloads, manifest_paths=None, available_audio_assets=()):
    """Return a site projection without changing the source curriculum.

    The caller supplies the canonical edition metadata and reviewed artifact
    paths. This function does not choose an edition, infer counts, or hash files.
    """
    if not isinstance(source, dict) or not isinstance(source.get("entries"), list):
        raise ValueError("source curriculum must contain an entries list")
    if not isinstance(source.get("counts"), dict):
        raise ValueError("source curriculum must contain counts")
    required_metadata = ("schema", "edition", "edition_id", "edition_label", "lessons_path")
    if any(not isinstance(metadata.get(key), str) or not metadata[key].strip() for key in required_metadata):
        raise ValueError("explicit schema, edition, edition ID, label, and lessons path are required")
    if metadata["lessons_path"] not in {"./lessons.json", "./lessons-0.2.json"}:
        raise ValueError("lesson path is outside the public lesson allowlist")
    if not isinstance(downloads, dict):
        raise ValueError("download paths must be supplied as a mapping")
    if set(downloads) - DOWNLOAD_KEYS:
        raise ValueError("download mapping contains an unsupported artifact key")
    for required in ("fresh_apkg", "upgrade_apkg", "tsv", "readme", "manifest", "attribution"):
        if required not in downloads:
            raise ValueError("missing required artifact path: " + required)
    if "frequency_preview_upgrade_apkg" in downloads:
        if not isinstance(manifest_paths, dict) or manifest_paths.get("frequency_preview_upgrade_apkg") != downloads["frequency_preview_upgrade_apkg"]:
            raise ValueError("predecessor upgrade path must be present in the verified manifest")
    safe_downloads = {key: _artifact_path(path) for key, path in downloads.items()}

    counts = {key: value for key, value in source["counts"].items()
              if key in COUNT_FIELDS and isinstance(value, (int, float))}
    result = {
        "schema": metadata["schema"],
        "edition": metadata["edition"],
        "edition_id": metadata["edition_id"],
        "edition_label": metadata["edition_label"],
        "edition_status": "canonical",
        "lessons_path": metadata["lessons_path"],
        "progress_migration_from": [PUBLIC_PROGRESS_KEY],
        "downloads": safe_downloads,
        "counts": counts,
        "entries": [_entry(entry, frozenset(available_audio_assets)) for entry in source["entries"]],
    }
    if counts.get("audio") is not None:
        counts["audio"] = sum(bool(entry.get("audio_filename") or entry.get("audio_url"))
                               for entry in result["entries"])
    for flag in ("published", "human_reviewed", "listener_measured", "verified_ipa"):
        if flag in metadata and isinstance(metadata[flag], bool):
            result[flag] = metadata[flag]
    if isinstance(metadata.get("counts_scope"), str) and metadata["counts_scope"].strip():
        result["counts_scope"] = metadata["counts_scope"]
    for key, allowed in {
        "pronunciation_guide_path": {"./pronunciation-guide.json", "./data/pronunciation.json"},
        "site_manifest_path": {"./site-manifest.json"},
    }.items():
        value = metadata.get(key)
        if value in allowed:
            result[key] = value
    _reject_local_provenance(result)
    return result
