#!/usr/bin/env python3
"""Project an explicit public learner bundle into the site curriculum shape."""
import hashlib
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
ENTRY_LIST_FIELDS = frozenset({"prerequisite_lessons"})
REFERENCE_ID = re.compile(r"(?:sense-\d+(?:[_-]i?\d+)*|bmdef:\d+(?::\d+)?|[\w'-]+\.\.\d+)$", re.I)
SHA256 = re.compile(r"[a-f0-9]{64}$", re.I)
EVIDENCE_CLASSES = frozenset({"source_attested", "model_proposed", "rule_derived", "machine_proposed",
                              "unverified", "not_evaluated", "not_supplied", "selected_unverified"})
REFERENCE_RELATIONS = frozenset({"selected", "alternative", "related", "unresolved", "model_proposed_replacement",
                                  "same_sense", "not_same_sense", "supports", "partial_support"})
READINESS_AREAS = frozenset({"meaning", "written_form", "inflection", "pronunciation", "audio", "examples"})
READINESS_STATUSES = frozenset({
    "adopted_intent", "citation_target_selected_unverified", "invariant_expression", "machine_recommended",
    "model_composed", "model_proposed", "model_recommended", "not_assessed", "not_evaluated", "not_supplied",
    "recommended", "selected", "usable",
})
READINESS_SCOPES = frozenset({"common_indefinite_singular_citation", "invariant_calendar_expression"})
LESSON_ID = re.compile(r"[a-z][a-z0-9-]{1,63}$")
LINEAGE_ID = re.compile(r"[a-z][a-z0-9_.:-]{2,63}$", re.I)
# Anki's generated GUID alphabet includes printable punctuation. Values are
# retained only after exact membership in the independently parsed active deck.
NOTE_GUID = re.compile(r"[!-~]{8,64}$")
RELATED_STATUSES = frozenset({"candidate_needs_review", "reviewed_related_candidate"})
RELATED_RELATIONS = frozenset({
    "Exact retrieval hit only; semantic equivalence and replacement are not adjudicated.",
    "Bound identity review link; this row receives a new scoped identity.",
})
RELATED_ID = re.compile(r"(?:us[cl][a-z0-9_]{10,32}|[a-z][a-z0-9_.:-]{2,63})$", re.I)
PRONUNCIATION_STATUSES = frozenset({
    "citation_target_selected_unverified", "not_assessed", "not_evaluated", "synthetic_approximation_unverified",
})
PUBLIC_CAUTION_REPLACEMENTS = {
    "heldout_frozen_pronunciation_calibration_transfer": "pronunciation evidence is limited",
    "native_synonym_heldout_frozen_calibration_transfer": "native synonym evidence is limited",
    "written_neighbor_collision_events": "Written-form neighbors exist; their meanings remain unresolved.",
    "native_collision_neighbor_semantics_unresolved": "Neighboring native meanings remain unresolved.",
    "independently_agreed_native_model_semantics": "Independent models agreed on this proposed meaning.",
    "proxy_scores_not_listener_measurements": "Pronunciation scores come from automated checks. Listener measurements are unavailable for this draft.",
    "high_confusion_risk": "High confusion risk.",
}
APPROVED_SOURCES = {
    "saldo": "SALDO", "dannet": "DanNet", "bokmaalsordboka": "Bokmålsordboka",
    "bokmålsordboka": "Bokmålsordboka",
    "uib_nb_lemma": "UiB Norwegian lemma",
    "saldo_morph": "SALDO Morphology", "dannet_cor": "DanNet/COR", "lexin": "LEXIN",
    "uib_nb_historical": "UiB Norwegian pronunciation dictionary",
    "cor": "COR", "nb_uttale": "NB Uttale", "wordnet_saldo": "WordNet–SALDO",
    "apertium": "Apertium",
}
REFERENCE_ROLES = {
    "814b8b68e812e5bd907a8ef6dd4f287b8b5e73443ad1d9113a45b9cdafc2018d": "historical_selected_anchor",
    "3f23420e66750bcd540a0425a43a400dd1f5b9f3d5faabcd22daec85f9f0d1e9": "exact_source_witness",
    "6194a83b27c943d15ce9830a4f75171a8cb71b66bda6b5482e8334ee8b820e0a": "broader_related_anchor",
    "1caffc95ea70a5021bb186efc5bceeff924bad2a587ffa4070e2bcaced5c426a": "construction_specific_witness",
    "4af2f34fbcd90736c2c2a3fe1a3902e78886dd671cdbee3fcb053eee22800d68": "exact_reflexive_witness",
}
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
        return {"sense_id": value} if REFERENCE_ID.fullmatch(value) else None
    if not isinstance(value, dict):
        return None
    result = {}
    source = value.get("source")
    if source is None and value.get("resource_id") == "uib_nb_lemma":
        source = "uib_nb_lemma"
    if isinstance(source, str) and source.lower() in APPROVED_SOURCES:
        result["source"] = APPROVED_SOURCES[source.lower()]
        result["source_alias"] = source.lower()
    country = value.get("country", value.get("language"))
    if isinstance(country, str) and country.lower() in COUNTRIES:
        result["country"] = country.lower()
    for raw_key in ("source_snapshot_sha256", "source_sha256"):
        digest = value.get(raw_key)
        if isinstance(digest, str) and SHA256.fullmatch(digest):
            result["source_snapshot_sha256"] = digest.lower()
            break
    article_digest = value.get("article_source_sha256")
    if isinstance(article_digest, str) and SHA256.fullmatch(article_digest):
        result["article_source_sha256"] = article_digest.lower()
    for raw_key in ("source_record_sha256", "record_sha256", "article_sha256", "canonical_record_sha256",
                    "member_sha256"):
        digest = value.get(raw_key)
        if isinstance(digest, str) and SHA256.fullmatch(digest):
            result["source_record_sha256"] = digest.lower()
            break
    for raw_key in ("source_sense_id", "sense_id", "native_id", "source_lexeme_id", "source_record_id",
                    "resource_id", "member_id"):
        native_id = value.get(raw_key)
        if isinstance(native_id, str) and REFERENCE_ID.fullmatch(native_id):
            result["sense_id"] = native_id
            break
    if value.get("attests_project_form") is False:
        result["attests_project_form"] = False
    if value.get("selected") is True:
        result["selection_status"] = "selected"
        result["relation"] = "selected"
    elif value.get("selected") is False:
        result["selection_status"] = "alternative"
        result["relation"] = "alternative"
    elif value.get("selected") is None and "selected" in value:
        result["selection_status"] = "unresolved"
        result["relation"] = "unresolved"
    elif value.get("relation") in REFERENCE_RELATIONS:
        result["relation"] = value["relation"]
    elif value.get("relation_to_intent") == "supported":
        result["relation"] = "supports"
        result["selection_status"] = "supported"
    elif value.get("relation_to_intent") == "partial":
        result["relation"] = "partial_support"
        result["selection_status"] = "partial"
    if value.get("selection_status") in {"selected", "alternative", "not_selected", "unresolved", "not_applicable", "model_proposed"}:
        result["selection_status"] = value["selection_status"]
    evidence = value.get("evidence_class")
    if evidence in EVIDENCE_CLASSES:
        result["evidence_class"] = evidence
    role = value.get("evidence_role")
    if isinstance(role, str):
        role_digest = hashlib.sha256(role.encode("utf-8")).hexdigest()
        if role_digest in REFERENCE_ROLES:
            result["reference_role"] = REFERENCE_ROLES[role_digest]
    if result.get("source") or result.get("sense_id"):
        return result
    return None


def _entry(source, available_audio_assets, available_lesson_ids=None):
    if not isinstance(source, dict):
        raise ValueError("curriculum entries must be objects")
    result = {key: value for key, value in source.items()
              if key in ENTRY_SCALAR_FIELDS and isinstance(value, (str, int, float, bool))}
    if not isinstance(result.get("candidate_id"), str) or not isinstance(result.get("form"), str):
        raise ValueError("each public entry needs a candidate ID and form")
    for key in ENTRY_LIST_FIELDS:
        values = source.get(key)
        if isinstance(values, list):
            valid = []
            unmatched = []
            untyped_count = 0
            for item in values:
                if not isinstance(item, str) or not LESSON_ID.fullmatch(item):
                    untyped_count += 1
                elif available_lesson_ids is None or item in available_lesson_ids:
                    valid.append(item)
                else:
                    unmatched.append(item)
            result[key] = valid
            if unmatched:
                result["unmatched_prerequisite_lessons"] = unmatched
            if untyped_count:
                result["unmatched_prerequisite_lesson_count"] = untyped_count
    evidence_sources = [("entry_evidence", source.get("evidence_refs")),
                        ("meaning_review", source.get("meaning_review_refs"))]
    clarification = source.get("source_clarification")
    if isinstance(clarification, dict):
        evidence_sources.append(("source_clarification", clarification.get("evidence_refs")))
    references = []
    for scope, evidence_source in evidence_sources:
        if isinstance(evidence_source, list):
            for item in evidence_source:
                projected_ref = _reference(item)
                if projected_ref:
                    projected_ref["source_scopes"] = [scope]
                    prior = next((ref for ref in references
                                  if {key: value for key, value in ref.items() if key != "source_scopes"}
                                  == {key: value for key, value in projected_ref.items() if key != "source_scopes"}), None)
                    if prior is None:
                        references.append(projected_ref)
                    elif scope not in prior["source_scopes"]:
                        prior["source_scopes"].append(scope)
    if references:
        result["evidence_refs"] = references
    omissions = {"untyped_reference_withheld": 0, "unscoped_reference_withheld": 0}
    meaning_refs = source.get("meaning_review_refs")
    if isinstance(meaning_refs, list):
        for item in meaning_refs:
            if isinstance(item, str) and not REFERENCE_ID.fullmatch(item):
                omissions["untyped_reference_withheld"] += 1
            elif isinstance(item, dict) and _reference(item) is None:
                omissions["unscoped_reference_withheld"] += 1
    if any(omissions.values()):
        result["source_reference_omissions"] = omissions
    for key in ("selected_sense_sv", "selected_sense_da", "selected_sense_nb"):
        value = result.get(key)
        if isinstance(value, str) and value.lower() == "none":
            result[key] = None
        elif isinstance(value, str) and value and not REFERENCE_ID.fullmatch(value):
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
            if pair.get("scope") in READINESS_SCOPES:
                projected_pair["scope"] = pair["scope"]
            if area in READINESS_AREAS and projected_pair:
                result["successor_readiness"][area] = projected_pair
    country_support = source.get("country_support")
    if isinstance(country_support, dict):
        result["country_support"] = {country: value for country, value in country_support.items()
                                      if country in COUNTRIES and value in {"supported", "partial", "contradicted",
                                                                            "unknown", "unsupported", "not_assessed",
                                                                            "not_evaluated"}}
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
    if "written_neighbor_collision_events" in raw_cautions:
        collision_warning = PUBLIC_CAUTION_REPLACEMENTS["written_neighbor_collision_events"]
        if collision_warning not in public_cautions:
            public_cautions.append(collision_warning)
    if raw_cautions:
        result["cautions"] = public_cautions
    related = source.get("related_candidates")
    if isinstance(related, list):
        projected_related = []
        for item in related:
            if not isinstance(item, dict):
                continue
            candidate_id = item.get("candidate_id")
            review_status = item.get("review_status")
            relation = item.get("relation_to_intent")
            if (isinstance(candidate_id, str) and RELATED_ID.fullmatch(candidate_id)
                    and review_status in RELATED_STATUSES and relation in RELATED_RELATIONS):
                projected_related.append({
                    "candidate_id": candidate_id,
                    "review_status": review_status,
                    "relation": ("unresolved_retrieval_match" if review_status == "candidate_needs_review"
                                 else "related_identity_review"),
                    "reason": ("Retrieval match only; equivalence and replacement remain unreviewed."
                               if review_status == "candidate_needs_review"
                               else "Related identity requires separate review."),
                })
        if projected_related:
            result["related_candidates"] = projected_related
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


def project_curriculum(source, *, metadata, downloads, manifest_paths=None, available_audio_assets=(),
                       available_lesson_ids=None):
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
        "edition_status": "preview",
        "edition_binding": "successor",
        "release_status": "preview",
        "selection_status": "model_proposed",
        "lessons_path": metadata["lessons_path"],
        "progress_migration_from": [PUBLIC_PROGRESS_KEY],
        "downloads": safe_downloads,
        "counts": counts,
        "entries": [_entry(entry, frozenset(available_audio_assets),
                           frozenset(available_lesson_ids) if available_lesson_ids is not None else None)
                    for entry in source["entries"]],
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
    if metadata.get("lineage_path") == "./data/lineage.json":
        result["lineage_path"] = "./data/lineage.json"
    _reject_local_provenance(result)
    return result


def project_lineage(source, *, active_candidate_ids, active_note_guids):
    """Reduce historical lineage to identity links, unresolved status and holds."""
    if not isinstance(source, dict):
        raise ValueError("lineage source must be an object")
    history = source.get("historical_unresolved")
    ambiguous = source.get("ambiguous_lineage")
    if not isinstance(history, list) or not isinstance(ambiguous, list):
        raise ValueError("lineage source must contain historical and ambiguous lists")
    if len(history) != 20 or len(ambiguous) != 1:
        raise ValueError("successor lineage must retain 20 historical links and one unresolved ambiguity")
    active_ids = frozenset(active_candidate_ids)
    active_guids = frozenset(active_note_guids)
    projected_history = []
    seen_guids = set()
    for item in history:
        if not isinstance(item, dict) or not isinstance(item.get("historical_record"), dict):
            raise ValueError("historical lineage rows must contain an identity record")
        historical_id = item["historical_record"].get("candidate_id")
        replacement_id = item.get("replacement_candidate_id")
        if (not isinstance(historical_id, str) or not LINEAGE_ID.fullmatch(historical_id)
                or historical_id in active_ids):
            raise ValueError("historical lineage ID is invalid or active")
        if (not isinstance(replacement_id, str) or not LINEAGE_ID.fullmatch(replacement_id)
                or replacement_id not in active_ids):
            raise ValueError("lineage replacement must point to an active learner ID")
        if item.get("relation") != "model_proposed_replacement":
            raise ValueError("historical replacement relation must remain model-proposed")
        result = {
            "historical_candidate_id": historical_id,
            "status": "unresolved",
            "relation": "model_proposed_replacement",
            "replacement_candidate_id": replacement_id,
            "hold_reason": "Historical identity remains unresolved; the model-proposed replacement requires separate review.",
        }
        guid = item.get("replacement_note_guid")
        if guid is not None:
            if not isinstance(guid, str) or not NOTE_GUID.fullmatch(guid):
                raise ValueError("replacement note GUID is invalid")
            if guid not in active_guids or guid in seen_guids:
                raise ValueError("replacement note GUID is absent or duplicated in the active deck")
            result["replacement_note_guid"] = guid
            seen_guids.add(guid)
        projected_history.append(result)
    projected_ambiguous = []
    for item in ambiguous:
        if not isinstance(item, dict):
            raise ValueError("ambiguous lineage rows must be objects")
        historical_id = item.get("historical_candidate_id")
        candidate_ids = item.get("candidate_ids")
        if (not isinstance(historical_id, str) or not LINEAGE_ID.fullmatch(historical_id)
                or not isinstance(candidate_ids, list) or len(candidate_ids) != 2
                or any(not isinstance(value, str) or not LINEAGE_ID.fullmatch(value)
                       or value not in active_ids for value in candidate_ids)
                or len(set(candidate_ids)) != 2):
            raise ValueError("ambiguous lineage must link two distinct active candidate IDs")
        if item.get("relation") != "unresolved_split_or_extension":
            raise ValueError("ambiguous lineage relation must remain unresolved")
        projected_ambiguous.append({
            "historical_candidate_id": historical_id,
            "candidate_ids": list(candidate_ids),
            "status": "unresolved",
            "relation": "unresolved_split_or_extension",
            "hold_reason": "The historical identity may be a split or an extension; equivalence remains unresolved.",
        })
    return {
        "schema": "uscan_public_learner_lineage_0_1",
        "counts": {"historical_unresolved": len(projected_history), "ambiguous_relations": len(projected_ambiguous)},
        "historical_unresolved": projected_history,
        "ambiguous_lineage": projected_ambiguous,
    }
