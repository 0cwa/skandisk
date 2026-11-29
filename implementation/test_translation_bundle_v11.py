"""Behavioral regressions for the bounded selected-source export contract."""
from __future__ import annotations

import copy
import gzip
import json
from pathlib import Path
import tempfile
import unittest

from uscan_translation_bundle_v11 import (
    BuildError, INPUTS, OUTPUT, ROOT, GRAMMAR_PATH, NATIVE_PACKET, SV_DA_PACKET,
    build_bundle, build_native_packet, digest, encoded, native_digest,
    repository_bundle, verify,
)


def ref(country="sv", form="läsa", pos="vb", sense="läsa..1", **extra):
    return {"country": country, "native_form": form, "source_pos_raw": pos,
            "source": "saldo", "source_sense_id": sense, "source_lexeme_id": "läsa..vb.1",
            "source_sha256": "a" * 64, "record_sha256": "b" * 64,
            "selected": True, "evidence_class": "source_attested", **extra}


def entry(candidate="read", form="lese", pos="VERB", refs=None, **extra):
    return {"candidate_id": candidate, "form": form, "pos": pos,
            "english_definition": "Read written material.", "learner_eligible": True,
            "evidence_refs": [ref()] if refs is None else refs, **extra}


def bundle(*documents):
    return build_bundle([(f"input-{i}.json", encoded(document)) for i, document in enumerate(documents)])


def role_documents(rows):
    declarations = {"schema": "uscan_grammar_function_lexicon_t15_v1",
                    "status": "operational_symbols_not_open_class_core", "entries": rows}
    targets = {"schema": "uscan_learner_preview_0_1", "entries": [
        {"candidate_id": row["semantic_role"] + ":" + row["symbol"], "form": row["symbol"],
         "pos": "FUNCTION", "stream": "grammar_functions", "english_provenance": "role_interpretation",
         "english_definition": row["semantic_role"], "text_preview_eligible": True}
        for row in rows]}
    overlay = {"schema": "uscan_learner_meaning_overlay_0_2", "entries": [], "extra_source_annotations": []}
    return declarations, targets, overlay


def role_row(role="pronoun.1sg.subject", symbol="jeg", forms=None, **extra):
    return {"semantic_role": role, "symbol": symbol, "source_forms": {"sv": ["jag"]} if forms is None else forms,
            "semantic_role_status": "native_POS_person_number_case_and_exact_ambiguous_entry_guarded",
            "semantic_role_evidence_class": "model_proposed", "evidence_class": "model_proposed", **extra}


def native_documents(article=None):
    if article is None:
        article = {"article_id": 12, "word_class": "VERB", "body": {"definitions": [
            {"id": 2, "type_": "definition", "elements": [
                {"type_": "explanation", "content": "source definition must not be exported"}]}]},
            "lemmas": [{"id": 34, "lemma": "gi", "paradigm_info": [
                {"tags": ["VERB"], "paradigm_id": 1, "to": None, "from": "1996-01-01",
                 "standardisation": "STANDARD", "inflection": [
                     {"tags": ["Pres"], "word_form": "gir"}, {"tags": ["Past"], "word_form": "ga"},
                     {"tags": ["Past"], "word_form": "gav"}, {"tags": ["Pres", "Pass"], "word_form": "gis"}]}]}]}
    raw = gzip.compress(encoded({"12": article}), mtime=0)
    row = entry("give", "ge", refs=[{
        "country": "nb", "resource_id": "uib_nb_lemma", "source_sha256": "b" * 64,
        "article_source_sha256": "c" * 64, "canonical_record_sha256": native_digest(article),
        "member_id": "bm:12:34", "source_sense_id": "bmdef:12:2", "native_form": "gi", "source_pos": "VERB",
    }], project_inflection={"infinitive": "ge", "present": "ger", "past": "gav"})
    core = {"schema": "uscan_learner_core_additions_0_2", "entries": [row], "source_hashes": {
        "uib_nb_article_json_gz": {"actual_sha256": "c" * 64, "reference_expected_sha256": digest(raw)}}}
    return core, raw, article


class TranslationBundleTests(unittest.TestCase):
    def test_source_languages_are_separate_and_senses_are_not_collapsed(self):
        rows = [
            entry("smile", "smile", refs=[ref(form="le", sense="le..1")]),
            entry("laugh", "skratta", refs=[ref(country="da", form="le", pos="v", sense="sense-laugh")]),
            entry("read-other", "lese", refs=[ref(sense="läsa..2")]),
        ]
        result = bundle(rows)
        self.assertEqual(len(result["mappings"]), 3)
        self.assertEqual({m["source_language"]: m["target_text"] for m in result["mappings"] if m["source_text"] == "le"},
                         {"sv": "smile", "da": "skratta"})
        self.assertEqual(len({m["id"] for m in result["mappings"]}), 3)
        self.assertTrue(all(m["evidence_class"] == "model_proposed" for m in result["mappings"]))
        self.assertIsNone(result["mappings"][0]["intent_id"])

    def test_whole_record_overlay_drops_old_countries_and_missing_slots(self):
        old = entry(refs=[ref(), ref(country="da", form="læse", pos="v")],
                    project_inflection={"present": "leser"})
        newer = entry(form="lesa", refs=[ref()])
        result = bundle([old], [newer])
        self.assertEqual([(m["source_language"], m["target_text"]) for m in result["mappings"]], [("sv", "lesa")])
        self.assertEqual(result["counts"]["superseded_rows"], 1)
        self.assertEqual(result["mappings"][0]["input_ref"]["path"], "input-1.json")
        held = entry(refs=[ref()], successor_readiness={"meaning": {"status": "provisional"}})
        result = bundle([old], [held])
        self.assertEqual(result["mappings"], [])
        self.assertIn("meaning_not_ready", result["gaps"]["reasons"])

    def test_native_comparison_surfaces_and_unselected_refs_do_not_admit(self):
        row = entry(refs=[ref(selected=False), ref(form="alternativ", selected=None)],
                    native_forms_by_country={"sv": "läsa", "da": "læse", "nb": "lese"})
        result = bundle([row])
        self.assertEqual(result["mappings"], [])
        self.assertEqual(result["gaps"]["reasons"], {"no_selected_source_binding": 3})

    def test_nested_selected_binding_excludes_alternative_and_prose_forms(self):
        selected = {"native_record": {"source": "saldo", "source_form": "läsa", "source_pos_raw": "vb",
                                      "source_sense_id": "läsa..1", "lexeme_id": "läsa..vb.1",
                                      "native_definition": "Must not be copied"},
                    "source_sha256": "a" * 64, "record_sha256": "b" * 64}
        row = entry(refs=[ref(form="unrelated")], selected_source_basis={
            "stable_shared_intent_id": "intent-read",
            "selected_native_witnesses_by_country": {"sv": [selected]},
            "native_alternatives_by_country": {"sv": [{**selected, "native_record": {**selected["native_record"], "source_form": "alternative"}}]},
            "form_choice": {"source_forms_by_country": {"da": "læse (from a description)"}},
        })
        result = bundle([row])
        self.assertEqual([m["source_text"] for m in result["mappings"]], ["läsa"])
        self.assertEqual(result["mappings"][0]["intent_id"], "intent-read")
        self.assertNotIn("Must not be copied", encoded(result).decode())
        self.assertNotIn("alternative", encoded(result).decode())

    def test_meaning_context_uses_selected_forms_not_form_retrieval_hits(self):
        row = entry("answer", "svara", refs=[ref(form="svara", selected=None)], selected_source_basis={
            "intent_id": "answer.question",
            "native_forms_by_country": {"sv": "besvara"},
            "meaning_context_review": {"native_intent_witness_refs": [{
                "country": "sv", "source": "saldo", "source_pos_raw": "vb",
                "source_sense_id": "besvara..1", "source_sha256": "a" * 64,
            }]},
        })
        result = bundle([row])
        self.assertEqual(result["mappings"][0]["source_text"], "besvara")
        self.assertEqual(result["mappings"][0]["intent_id"], "answer.question")

    def test_buy_identity_repair_supersedes_form_refs(self):
        row = entry("buy", "køpa", refs=[ref(form="betala", sense="pay..1")], selected_source_basis={
            "related_intent": {"relationship_kind": "versioned_identity_link_correction",
                               "stable_shared_intent_id": "intent-buy",
                               "selected_native_witness_refs_by_country": {"sv": ref(form="köpa", sense="köpa..1")}},
        })
        result = bundle([row])
        self.assertEqual([(m["source_text"], m["intent_id"]) for m in result["mappings"]], [("köpa", "intent-buy")])

    def test_pos_mismatch_and_finite_function_targets_are_withheld(self):
        result = bundle([
            entry("cooperate", "samarbeta", refs=[ref(form="samarbete", pos="nn")]),
            entry("modal.ability.present:kan", "kan", "FUNCTION", refs=[ref(form="kunna")]),
        ])
        self.assertEqual(result["mappings"], [])
        self.assertIn("pos_transfer_not_supported", result["gaps"]["reasons"])
        self.assertIn("target_pos_not_typed", result["gaps"]["reasons"])

    def test_present_requires_selected_sense_link_and_explicit_target_cell(self):
        source = ref(form="läser", source_tag="pres ind aktiv", source_pos_raw=None, source="saldo_morph")
        row = entry(refs=[ref(), source], project_inflection={"infinitive": "lese", "present": "leser"})
        result = bundle([row])
        present = next(m for m in result["mappings"] if m["source_text"] == "läser")
        self.assertEqual((present["target_text"], present["source_slot"], present["target_slot"]), ("leser", "present", "present"))
        no_cell = copy.deepcopy(row)
        no_cell.pop("project_inflection")
        result = bundle([no_cell])
        self.assertEqual([m["source_text"] for m in result["mappings"]], ["läsa"])
        self.assertIn("target_slot_not_selected", result["gaps"]["reasons"])
        unrelated = copy.deepcopy(row)
        unrelated["evidence_refs"][1]["source_sense_id"] = "unselected-sense"
        self.assertEqual([m["source_text"] for m in bundle([unrelated])["mappings"]], ["läsa"])
        wrong_tag = copy.deepcopy(row)
        wrong_tag["evidence_refs"][1]["source_tag"] = "Pres"
        self.assertEqual([m["source_text"] for m in bundle([wrong_tag])["mappings"]], ["läsa"])

    def test_plural_target_does_not_map_singular_lemma(self):
        row = entry("money", "penger", "NOUN", refs=[ref(country="nb", form="penge", pos="NOUN", source_inflected_form="penger")],
                    grammatical_number="plural", source_inflection={"source_lemma": "penge", "attested_plural": "penger"})
        result = bundle([row])
        self.assertEqual([(m["source_text"], m["target_text"], m["source_slot"]) for m in result["mappings"]], [("penger", "penger", "plural")])
        row["evidence_refs"][0].pop("source_inflected_form")
        self.assertEqual(bundle([row])["mappings"], [])

    def test_gender_alone_is_not_a_part_of_speech(self):
        row = entry("house", "hus", "NOUN", refs=[ref(country="nb", form="hus", pos="Neuter")])
        self.assertEqual(bundle([row])["mappings"], [])
        row["evidence_refs"][0]["source_pos_raw"] = ["Neuter", "NOUN"]
        self.assertEqual(len(bundle([row])["mappings"]), 1)

    def test_typed_native_forms_transfer_selected_irregular_cells_and_all_alternatives(self):
        core, raw, _ = native_documents()
        packet = build_native_packet("input-0.json", encoded(core), raw)
        result = bundle(core, packet)
        finite = [row for row in result["mappings"] if row["source_slot"] in {"present", "past"}]
        self.assertEqual({(row["source_text"], row["target_text"], row["source_slot"]) for row in finite},
                         {("gir", "ger", "present"), ("ga", "gav", "past"), ("gav", "gav", "past")})
        self.assertEqual(packet["counts"]["unique_typed_forms"], 3)
        self.assertNotIn("gis", {row["source_text"] for row in result["mappings"]})
        self.assertTrue(all(row["evidence_class"] == "model_proposed" for row in finite))
        for row in finite:
            observed = row["source_refs"][0]
            self.assertEqual(observed["source_sha256"], digest(raw))
            self.assertEqual(observed["selected_article_source_sha256"], "c" * 64)
            self.assertEqual(observed["evidence_class"], "source_attested")
            self.assertFalse(observed["attests_project_form"])
        self.assertNotIn("source definition must not be exported", encoded(packet).decode())
        self.assertNotIn("source definition must not be exported", encoded(result).decode())

    def test_native_source_replay_checks_full_article_identity_not_just_surviving_ids(self):
        core, raw, article = native_documents()
        changed = copy.deepcopy(article)
        changed["body"]["definitions"][0]["elements"][0]["content"] = "changed meaning"
        changed_raw = gzip.compress(encoded({"12": changed}), mtime=0)
        # Even an explicitly pinned second snapshot cannot bridge a changed
        # article by its surviving numeric article, lemma and sense IDs.
        core["source_hashes"]["uib_nb_article_json_gz"]["reference_expected_sha256"] = digest(changed_raw)
        with self.assertRaisesRegex(BuildError, "full selected article identity"):
            build_native_packet("input-0.json", encoded(core), changed_raw)
        with self.assertRaisesRegex(BuildError, "snapshot is not pinned"):
            build_native_packet("input-0.json", encoded(core), raw)

    def test_native_selected_lemma_and_definition_must_belong_to_the_exact_article(self):
        core, raw, article = native_documents()
        core["entries"][0]["evidence_refs"][0]["member_id"] = "bm:12:35"
        with self.assertRaisesRegex(BuildError, "lemma or native definition"):
            build_native_packet("input-0.json", encoded(core), raw)
        changed = copy.deepcopy(article)
        definition = changed["body"]["definitions"].pop()
        changed["body"]["definitions"] = [{"id": 7, "type_": "definition", "elements": [
            {"type_": "sub_article", "article": {"body": {"definitions": [definition]}}}]}]
        rebound, rebound_raw, _ = native_documents(changed)
        with self.assertRaisesRegex(BuildError, "lemma or native definition"):
            build_native_packet("input-0.json", encoded(rebound), rebound_raw)

    def test_native_packet_rejects_mistyped_passive_or_corrupted_observations(self):
        core, raw, article = native_documents()
        packet = build_native_packet("input-0.json", encoded(core), raw)
        for mutate in (
            lambda row: row.update(tags=["Pres", "Pass"]),
            lambda row: row.update(record_sha256="e" * 64),
            lambda row: row.update(source_pointer="/99/lemmas/0/paradigm_info/0/inflection/0"),
            lambda row: row.update(paradigm_to="2000-01-01"),
            lambda row: row.update(paradigm_tags=["NOUN"]),
        ):
            altered = copy.deepcopy(packet)
            mutate(altered["entries"][0]["forms"][0]["native_records"][0])
            with self.assertRaises(BuildError):
                bundle(core, altered)
        changed = copy.deepcopy(article)
        changed["lemmas"][0]["paradigm_info"][0]["inflection"][0]["tags"] = ["Pres", "Pass"]
        rebound, rebound_raw, _ = native_documents(changed)
        with self.assertRaisesRegex(BuildError, "lacks typed present or past"):
            build_native_packet("input-0.json", encoded(rebound), rebound_raw)

    def test_native_packet_cannot_restore_removed_target_cell_or_superseded_sense(self):
        core, raw, _ = native_documents()
        packet = build_native_packet("input-0.json", encoded(core), raw)
        newer = copy.deepcopy(core["entries"][0])
        newer["evidence_refs"][0]["selected"] = True
        newer["project_inflection"].pop("present")
        result = bundle(core, packet, [newer])
        self.assertNotIn("gir", {row["source_text"] for row in result["mappings"]})
        self.assertIn("target_slot_not_selected", result["gaps"]["reasons"])
        newer["evidence_refs"][0]["source_sense_id"] = "bmdef:12:8"
        result = bundle(core, packet, [newer])
        self.assertFalse(any(row["source_slot"] in {"present", "past"} for row in result["mappings"]))
        self.assertEqual(result["gaps"]["reasons"]["native_morphology_selected_binding_superseded"], 3)

    def test_native_packet_cohort_and_core_bytes_are_bound(self):
        core, raw, _ = native_documents()
        packet = build_native_packet("input-0.json", encoded(core), raw)
        for field, value in (("article_record_sha256", "e" * 64), ("source_pos_raw", "NOUN"),
                             ("source_lexeme_id", "35"), ("selected_entry_sha256", "e" * 64)):
            altered = copy.deepcopy(packet)
            altered["entries"][0][field] = value
            with self.assertRaises(BuildError):
                bundle(core, altered)
        altered = copy.deepcopy(packet)
        altered["entries"] = []
        with self.assertRaises(BuildError):
            bundle(core, altered)
        changed_core = copy.deepcopy(core)
        changed_core["entries"][0]["form"] = "invented"
        with self.assertRaisesRegex(BuildError, "different selected core bytes"):
            bundle(changed_core, packet)

    def test_native_packet_rejects_promoted_counts_or_evidence_limits_without_raw_source(self):
        core, raw, _ = native_documents()
        packet = build_native_packet("input-0.json", encoded(core), raw)
        mutations = [("counts", "source_slot_observations", packet["counts"]["source_slot_observations"] + 1),
                     ("limits", "cross_country_equivalence", True),
                     ("limits", "frame_eligibility", True),
                     ("limits", "source_morphology_attests_project_form", True),
                     ("limits", "source_morphology_attests_project_form", 0)]
        for section, field, value in mutations:
            with self.subTest(field=field):
                altered = copy.deepcopy(packet)
                altered[section][field] = value
                with self.assertRaises(BuildError):
                    bundle(core, altered)
        missing = copy.deepcopy(packet)
        missing["limits"].pop("frame_eligibility")
        with self.assertRaises(BuildError):
            bundle(core, missing)

    def test_controlled_scope_is_explicit_and_does_not_follow_every_finite_alias(self):
        result = repository_bundle()
        contract = result["controlled_clauses"]
        predicates = contract["predicates"]
        self.assertEqual({(row["candidate_id"], row["source_language"], row["source_slot"]) for row in predicates},
                         {("usl02_core_eat", "nb", slot) for slot in ("present", "past")} |
                         {("usl02_core_sleep", lang, slot) for lang, slot in (
                             ("sv", "present"), ("sv", "past"), ("da", "present"), ("da", "past"),
                             ("nb", "present"), ("nb", "past"))})
        by_id = {row["id"]: row for row in result["mappings"]}
        self.assertTrue(any(row["source_text"] == "gjør" and row["target_text"] == "gør"
                            for row in result["mappings"]))
        for predicate in predicates:
            self.assertTrue(all(by_id[key]["candidate_id"] == predicate["candidate_id"] for key in predicate["mapping_ids"]))
            temporal_intents = {by_id[key]["intent_id"] for key in predicate["temporal_mapping_ids"]}
            expected = set() if predicate["source_language"] == "sv" else {"essential.time.today"}
            if predicate["source_slot"] == "past" and predicate["source_language"] != "sv":
                expected.add("essential.time.yesterday")
            self.assertEqual(temporal_intents, expected)
        self.assertFalse(result["capabilities"]["sentence_translation"])

    def test_controlled_grammar_and_selected_sleep_scope_drift_fail_closed(self):
        inputs = [(path, (ROOT / path).read_bytes()) for path in INPUTS]
        changed = []
        for path, payload in inputs:
            if path == GRAMMAR_PATH:
                grammar = json.loads(payload)
                grammar["syntax"]["main_negation"] = "changed policy"
                payload = encoded(grammar)
            changed.append((path, payload))
        with self.assertRaisesRegex(BuildError, "existing operational grammar"):
            build_bundle(changed)
        changed = []
        for path, payload in inputs:
            if path.endswith("frequency_intent_learner_preview_0_4/recommended-meanings.json"):
                rows = json.loads(payload)
                sleep = next(row for row in rows if row["candidate_id"] == "usl02_core_sleep")
                sleep["selected_source_basis"]["related_intent"]["stable_shared_intent_id"] = "different-intent"
                payload = encoded(rows)
            changed.append((path, payload))
        with self.assertRaisesRegex(BuildError, "SV/DA native morphology"):
            build_bundle(changed)
        # Without that optional packet, the independent existing frame guard
        # must still reject a changed sleep intent instead of guessing a frame.
        without_sv_da_packet = [(path, payload) for path, payload in changed if path != SV_DA_PACKET]
        self.assertFalse(any(p["candidate_id"] == "usl02_core_sleep" for p in build_bundle(without_sv_da_packet)["controlled_clauses"]["predicates"]))

    def test_role_adapter_uses_declarations_not_phonetic_or_native_sense_claims(self):
        row = role_row(native_entries=[{"native_definition": "not-to-export"}],
                       pronunciation_anchors={"sv": [{"source_wordform": "unrelated-anchor"}]})
        result = bundle(*role_documents([row]))
        mapping = result["mappings"][0]
        self.assertEqual((mapping["source_text"], mapping["target_text"]), ("jag", "jeg"))
        self.assertEqual(mapping["source_kind"], "project_declaration")
        self.assertEqual(mapping["source_slot"], "pronoun.1sg.subject")
        self.assertEqual(mapping["evidence_class"], "model_proposed")
        self.assertEqual(mapping["source_refs"][0]["evidence_class"], "model_proposed")
        self.assertIsNone(mapping["source_refs"][0]["source_sense_id"])
        self.assertIsNone(mapping["intent_id"])
        self.assertNotIn("not-to-export", encoded(result).decode())
        self.assertNotIn("unrelated-anchor", encoded(result).decode())

    def test_all_declared_roles_participate_in_collision_guard(self):
        rows = [
            role_row("pronoun.2pl.subject", "ni", {"da": ["i"]}, evidence_class="owner_selected"),
            role_row("preposition.temporal", "i", {"da": ["I"]}),
            role_row("pronoun.2pl.object", "jer", {"sv": ["er"]}),
            role_row("possessive.2pl.invariant", "jeres", {"sv": ["er"]}),
            role_row("pronoun.3pl.subject", "de", {"nb": ["de"]}),
            role_row("demonstrative.plural", "de", {"nb": ["de"]}),
        ]
        result = bundle(*role_documents(rows))
        self.assertEqual(result["mappings"], [])
        self.assertEqual(result["gaps"]["reasons"]["role_surface_has_unhandled_competitor"], 3)
        self.assertEqual(result["function_role_adapter"]["source_declaration_rows"], 6)

    def test_known_competing_admitted_pronoun_roles_are_preserved(self):
        rows = [role_row("pronoun.3sg_masc.subject", "han", {"nb": ["han"]}),
                role_row("pronoun.3sg_masc.object", "ham", {"nb": ["han", "ham"]})]
        result = bundle(*role_documents(rows))
        candidates = [m for m in result["mappings"] if m["source_text"] == "han"]
        self.assertEqual({m["target_text"] for m in candidates}, {"han", "ham"})
        self.assertEqual(len({m["source_slot"] for m in candidates}), 2)
        self.assertEqual(len({m["id"] for m in candidates}), 2)

    def test_role_target_drift_or_superseding_meaning_blocks_admission(self):
        documents = role_documents([role_row()])
        changed_target = copy.deepcopy(documents)
        changed_target[1]["entries"][0]["form"] = "changed"
        self.assertEqual(bundle(*changed_target)["mappings"], [])
        changed_meaning = copy.deepcopy(documents)
        changed_meaning[2]["entries"] = [{"legacy_candidate_id": "pronoun.1sg.subject:jeg", "candidate_id": "new-meaning"}]
        self.assertEqual(bundle(*changed_meaning)["mappings"], [])
        newer = entry("new-meaning", refs=[], legacy_candidate_id="pronoun.1sg.subject:jeg")
        self.assertEqual(bundle(*documents, [newer])["mappings"], [])
        with self.assertRaises(BuildError):
            bundle(*documents[:2])

    def test_role_evidence_class_is_not_promoted_by_native_anchor(self):
        result = bundle(*role_documents([role_row(evidence_class="source_attested")]))
        self.assertEqual(result["mappings"], [])
        self.assertIn("role_declaration_evidence_not_supported", result["gaps"]["reasons"])
        selected = role_row("cardinal.9", "nio", {"da": ["ni"]}, evidence_class="owner_selected")
        mapping = bundle(*role_documents([selected]))["mappings"][0]
        self.assertEqual(mapping["target_evidence_class"], "owner_selected")
        self.assertEqual(mapping["evidence_class"], "model_proposed")

    def test_owner_symbol_cannot_drift_even_if_historical_target_also_changes(self):
        for role, replacement in (("pronoun.2pl.subject", "dere"), ("cardinal.9", "ni")):
            with self.subTest(role=role):
                changed = role_row(role, replacement, {"nb": [replacement]})
                # Both declaration and candidate/form lookup agree, but neither
                # is allowed to rewrite the owner's ni/nio selections.
                result = bundle(*role_documents([changed]))
                self.assertEqual(result["mappings"], [])
                self.assertIn("role_owner_selection_conflict", result["gaps"]["reasons"])

    def test_invariant_phrases_require_selected_hash_bound_decision(self):
        decision = {"schema": "uscan_essential_time_batch_0_1", "decisions": [{
            "proposal_id": "today", "intent_id": "time.today", "form": "i dag", "pos": "FUNCTION",
            "status": "machine_recommended", "morphology": "invariant_expression",
            "decision_evidence_class": "model_proposed", "native_forms": {"da": "i dag"},
        }]}
        chosen = ref("da", "i dag", "NOUN", "sense-today", source="dannet", witness_id="dannet:sense-today", source_pos="NOUN")
        chosen.pop("native_form")
        row = entry("today", "i dag", "FUNCTION", refs=[chosen], selected_source_basis={
            "intent": {"intent_id": "time.today", "source_row_sha256": digest(encoded(decision["decisions"][0]))},
            "selected_source_witnesses": ["dannet:sense-today"],
            "source_files_sha256": {"dannet": "a" * 64},
        })
        packet = {"schema": "uscan_time_source_packet_0_1", "decisions_sha256": digest(encoded(decision["decisions"])),
                  "sources": {"dannet": {"sha256": "a" * 64}}, "packets": [{
                      "intent_id": "time.today", "witnesses": [{"id": "dannet:sense-today", "country": "da",
                          "resource": "dannet", "sha256": "b" * 64, "native_form": "i dag",
                          "native_lexeme_id": "today-lexeme", "source_pos": "NOUN", "exact_citation": True,
                          "aggregate": False}, {"id": "dannet:unselected", "country": "da"}]}]}
        result = bundle([row], decision, packet)
        self.assertEqual(len(result["mappings"]), 1)
        self.assertEqual(result["mappings"][0]["kind"], "phrase")
        self.assertEqual(result["mappings"][0]["source_slot"], "invariant_expression")
        self.assertEqual(result["mappings"][0]["source_refs"][0]["source_pos_raw"], "NOUN")
        self.assertEqual(len(result["mappings"][0]["supporting_input_refs"]), 2)
        changed = copy.deepcopy(packet)
        changed["packets"][0]["witnesses"][0]["native_form"] = "unsupported"
        with self.assertRaises(BuildError):
            bundle([row], decision, changed)
        changed = copy.deepcopy(packet)
        changed["decisions_sha256"] = "c" * 64
        with self.assertRaises(BuildError):
            bundle([row], decision, changed)
        with self.assertRaises(BuildError):
            bundle([row], packet)

    def test_public_packet_rejects_an_incorrect_restricted_surface_hash(self):
        inputs = [(name, (ROOT / name).read_bytes()) for name in INPUTS]
        packet_path = next(path for path in INPUTS if path.endswith("source_packet_public_0_1.json"))
        packet = json.loads(dict(inputs)[packet_path])
        for group in packet["packets"]:
            for row in group["witnesses"]:
                if row["resource"] == "lexin":
                    self.assertIsNone(row["native_form"])
                    row["native_form_sha256"] = digest(encoded("different form"))
        with self.assertRaises(BuildError):
            build_bundle([(path, encoded(packet) if path == packet_path else raw) for path, raw in inputs])

    def test_private_source_text_does_not_escape_through_gap_reporting(self):
        row = entry(refs=[ref(form="private-source-text", source="lexin", native_definition="private-definition")])
        result = bundle([row])
        self.assertEqual(result["mappings"], [])
        self.assertNotIn("private-source-text", encoded(result).decode())
        self.assertNotIn("private-definition", encoded(result).decode())
        self.assertIn("source_not_exportable", result["gaps"]["reasons"])

    def test_unknown_hash_and_nynorsk_do_not_gain_identity_or_zero_counts(self):
        result = bundle([entry(refs=[ref(source_sha256=None), ref(country="nn", form="lesa")])])
        self.assertEqual(result["mappings"], [])
        self.assertIn("source_identity_missing", result["gaps"]["reasons"])
        self.assertIn("unsupported_source_language", result["gaps"]["reasons"])
        self.assertIsNone(result["gaps"]["unmeasured"]["sentence_accuracy"])

    def test_core_requires_direct_country_binding(self):
        row = entry(refs=[ref(country="nb", form="lese", selected=None)],
                    native_forms_by_country={"sv": "läsa", "da": "læse", "nb": "lese"})
        core = {"schema": "uscan_learner_core_additions_0_2", "entries": [row]}
        result = bundle(core)
        self.assertEqual([m["source_language"] for m in result["mappings"]], ["nb"])
        self.assertEqual(result["gaps"]["reasons"], {"no_selected_source_binding": 2})

    def test_duplicate_identity_and_unknown_document_schema_fail(self):
        with self.assertRaises(BuildError):
            bundle([entry(), entry()])
        with self.assertRaises(BuildError):
            bundle({"schema": "unexpected", "entries": [entry()]})

    def test_reproducible_provenance_and_exact_replay_reject_mutations(self):
        rows = [entry()]
        payload = encoded(rows)
        result = build_bundle([("one.json", payload)])
        self.assertEqual(encoded(result), encoded(build_bundle([("one.json", payload)])))
        mapping = result["mappings"][0]
        self.assertEqual(mapping["input_ref"], {"path": "one.json", "sha256": digest(payload)})
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for path in INPUTS:
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_bytes(payload)
            output = root / "translation.json"
            output.write_bytes(encoded(repository_bundle(root)))
            verify(output, root)
            parsed = json.loads(output.read_bytes())
            parsed["mappings"][0]["target_text"] = "invented"
            output.write_bytes(encoded(parsed))
            with self.assertRaises(BuildError):
                verify(output, root)
            output.write_bytes(encoded(repository_bundle(root)))
            (root / INPUTS[0]).write_bytes(payload + b"\n")
            with self.assertRaises(BuildError):
                verify(output, root)

    def test_committed_asset_replays_and_every_mapping_is_bound(self):
        result = verify(ROOT / OUTPUT)
        self.assertGreater(result["counts"]["mappings"], 0)
        self.assertEqual(len({m["id"] for m in result["mappings"]}), len(result["mappings"]))
        self.assertTrue(all(result["counts"]["mappings_by_language"][lang] > 0 for lang in ("sv", "da", "nb")))
        for mapping in result["mappings"]:
            self.assertEqual(mapping["input_ref"]["sha256"], result["input_hashes"][mapping["input_ref"]["path"]])
            self.assertEqual(mapping["source_slot"], mapping["target_slot"])
            self.assertTrue(mapping["source_refs"])
            for ref in mapping["source_refs"]:
                self.assertTrue(ref["source_sha256"])
                if ref.get("source_kind") == "project_declaration":
                    self.assertIsNone(ref["source_sense_id"])
                    self.assertEqual(ref["evidence_class"], "model_proposed")
                    self.assertEqual(ref["role_id"], mapping["source_slot"])
                else:
                    self.assertTrue(ref["source_sense_id"])


if __name__ == "__main__":
    unittest.main()
