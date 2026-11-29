"""Source and portable contract regressions using model-authored DEV fixtures.

All XML/Turtle records and alternate spellings below are artificial test data,
not native attestations or proposed language choices. No raw dataset is needed.
"""
from __future__ import annotations

from contextlib import contextmanager
import copy
import gzip
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

import uscan_translation_bundle_v11 as bundle
import uscan_translation_native_sv_da_v11 as native


INPUT_PATH = "dev-selected.json"
PACKET_PATH = "dev-native.json"
COR_LINK = "dn:word-10  owl:sameAs  cor:COR.10 .\n"


def saldo_entry(*, sense=None, forms=(), paradigm="dev-paradigm"):
    entry = ET.Element("LexicalEntry")
    rep = ET.SubElement(ET.SubElement(entry, "Lemma"), "FormRepresentation")
    for key, value in (("writtenForm", "sova"), ("lemgram", "sova..vb.1"),
                       ("partOfSpeech", "vb"), ("paradigm", paradigm)):
        ET.SubElement(rep, "feat", att=key, val=value)
    if sense is not None:
        ET.SubElement(entry, "Sense", id=sense)
    for surface, tag in forms:
        word = ET.SubElement(entry, "WordForm")
        ET.SubElement(word, "feat", att="writtenForm", val=surface)
        ET.SubElement(word, "feat", att="msd", val=tag)
    return ET.tostring(entry, encoding="unicode")


def cor_form(form_id, pairs):
    labels = ", ".join(json.dumps(f'"{surface}"-form ({tag})', ensure_ascii=False) + "@da"
                       for surface, tag in pairs)
    written = ", ".join(json.dumps(surface, ensure_ascii=False) + "@da"
                        for surface in sorted({surface for surface, _ in pairs}))
    return (f"cor:{form_id} rdf:type ontolex:Form ;\n"
            f"  rdfs:label {labels} ;\n"
            f"  ontolex:writtenRep {written} .\n")


def documents():
    forms = {
        "COR.10.200": [("sove", "vb.inf.akt")],
        "COR.10.203": [("sover", "vb.præs.akt")],
        # One physical COR ID can carry several typed literal alternatives.
        "COR.10.206": [("sov", "vb.præt.akt"), ("da-past-alt", "vb.præt.akt"),
                       ("dev-participle", "vb.perf.part")],
        "COR.10.209": [("sov", "vb.imp")],
        "COR.10.204": [("soves", "vb.præs.pass")],
    }
    cor_root = (
        "cor:COR.10 rdf:type ontolex:Word ;\n"
        "  lexinfo:partOfSpeech lexinfo:verb ;\n"
        "  owl:sameAs dn:word-10 ;\n"
        "  ontolex:canonicalForm cor:COR.10.200 ;\n"
        "  ontolex:otherForm cor:COR.10.203 , cor:COR.10.206 , cor:COR.10.209 , cor:COR.10.204 ;\n"
        "  ontolex:sense dn:sense-10 , dn:sense-11 .\n"
    )
    return {
        "saldo": "<Lexicon>" + saldo_entry(sense="sova..1") + "</Lexicon>",
        "saldo_morph": "<Lexicon>" + saldo_entry(forms=[
            ("sover", "pres ind aktiv"), ("sov", "pret ind aktiv"),
            ("sv-past-alt", "pret ind aktiv"), ("sov", "imper"),
            ("sovs", "pres ind s-form"), ("sovit", "sup aktiv"),
            ("sovande", "pres_part nom"),
        ]) + "</Lexicon>",
        "dannet": ('<Lexicon><LexicalEntry id="word-10">'
                   '<Lemma writtenForm="sove" partOfSpeech="v"/>'
                   '<Sense id="sense-10" synset="synset-10"/>'
                   '<Sense id="sense-11" synset="synset-11"/>'
                   '</LexicalEntry></Lexicon>'),
        "dannet_cor": "\n".join([COR_LINK, cor_root] +
                                [cor_form(form_id, pairs) for form_id, pairs in forms.items()]),
    }


def selected_entry():
    refs = []
    for lang, source, lemma, sense, lexeme, pos in (
        ("sv", "saldo", "sova", "sova..1", "sova..vb.1", "vb"),
        ("da", "dannet", "sove", "sense-10", "word-10", "v"),
    ):
        refs.append({"country": lang, "source": source, "native_form": lemma,
                     "source_sense_id": sense, "source_lexeme_id": lexeme,
                     "source_pos_raw": pos, "source_sha256": native.SOURCE_SPECS[source]["sha256"],
                     "selected": True, "evidence_class": "source_attested"})
    return {
        "candidate_id": "dev-native-verb", "form": "dev-target", "pos": "VERB",
        "english_definition": "Model-authored DEV meaning, not a native source claim.",
        "learner_eligible": True, "evidence_refs": refs,
        "project_inflection": {"infinitive": "dev-target", "present": "dev-present", "past": "dev-past"},
    }


def selected_state(entry, path=INPUT_PATH):
    payload = bundle.encoded([entry])
    current = {entry["candidate_id"]: (entry, path, False)}
    hashes = {path: bundle.digest(payload)}
    return current, hashes, bundle.sv_da_native_scope(current, hashes)


@contextmanager
def fixture(source_documents=None):
    sources = documents() if source_documents is None else source_documents
    with tempfile.TemporaryDirectory(prefix="native-sv-da-dev-") as directory:
        root = Path(directory)
        paths = {key: root / spec["filename"] for key, spec in native.SOURCE_SPECS.items()}
        for key in ("saldo", "saldo_morph"):
            paths[key].write_text(sources[key], encoding="utf-8")
        paths["dannet"].write_bytes(gzip.compress(sources["dannet"].encode("utf-8"), mtime=0))
        with zipfile.ZipFile(paths["dannet_cor"], "w") as archive:
            archive.writestr("cor.ttl", sources["dannet_cor"])
        specs = {key: {**spec, "sha256": native.digest(paths[key].read_bytes())}
                 for key, spec in native.SOURCE_SPECS.items()}
        # Patch the shared dictionary in place: the exporter imports its alias.
        with patch.dict(native.SOURCE_SPECS, specs):
            entry = selected_entry()
            current, hashes, scope = selected_state(entry)
            packet = native.build_packet(scope, paths)
            hashes[PACKET_PATH] = bundle.digest(bundle.encoded(packet))
            yield SimpleNamespace(paths=paths, entry=entry, current=current, hashes=hashes,
                                  scope=scope, packet=packet)


def row_for(packet, language):
    return next(row for row in packet["entries"] if row["source_language"] == language)


class TranslationNativeSvDaTests(unittest.TestCase):
    def test_sourceful_and_portable_round_trip_keep_all_active_alternatives(self):
        with fixture() as fx:
            self.assertEqual(native.validate_packet(fx.packet, fx.scope), fx.packet["entries"])
            self.assertEqual(native.build_packet(fx.scope, fx.paths), fx.packet)
            self.assertEqual(fx.packet["counts"]["unique_typed_forms"], 6)
            self.assertEqual(fx.packet["counts"]["source_slot_observations"], 6)
            for lang, alternate in (("sv", "sv-past-alt"), ("da", "da-past-alt")):
                row = row_for(fx.packet, lang)
                self.assertIsNone(row["hold_reason"])
                self.assertEqual(row["missing_slots"], [])
                self.assertEqual({(form["slot"], form["source_text"]) for form in row["forms"]},
                                 {("present", "sover"), ("past", "sov"), ("past", alternate)})
                for form in row["forms"]:
                    for ref in form["native_records"]:
                        self.assertEqual(ref["evidence_class"], "source_attested")
                        self.assertFalse(ref["attests_project_form"])
            da_past = [form for form in row_for(fx.packet, "da")["forms"] if form["slot"] == "past"]
            self.assertEqual({ref["source_record_id"] for form in da_past for ref in form["native_records"]},
                             {"COR.10.206"})
            self.assertIn("imper", row_for(fx.packet, "sv")["outside_scope"])
            self.assertIn("vb.perf.part", row_for(fx.packet, "da")["outside_scope"])
            self.assertIn("vb.præs.pass", row_for(fx.packet, "da")["outside_scope"])

    def test_swedish_semantic_lemma_and_paradigm_must_match_exactly(self):
        changes = [
            ("saldo", 'id="sova..1"', 'id="sova..2"', "native_semantic_record_missing"),
            ("saldo", 'val="sova..vb.1"', 'val="sova..vb.2"', "native_semantic_lemma_or_sense_mismatch"),
            ("saldo", 'val="sova"', 'val="other"', "native_semantic_lemma_or_sense_mismatch"),
            ("saldo_morph", 'val="dev-paradigm"', 'val="other-paradigm"', "native_morphology_missing"),
        ]
        for key, before, after, reason in changes:
            with self.subTest(source=key, replacement=after):
                source = documents()
                source[key] = source[key].replace(before, after)
                with fixture(source) as fx:
                    self.assertEqual(row_for(fx.packet, "sv")["hold_reason"], reason)
                    self.assertEqual(row_for(fx.packet, "sv")["forms"], [])
                    native.validate_packet(fx.packet, fx.scope)

    def test_danish_semantic_and_cor_ownership_require_exact_identities(self):
        changes = [
            ("dannet", 'id="sense-10"', 'id="sense-99"', "native_semantic_lemma_or_sense_mismatch"),
            ("dannet_cor", "  owl:sameAs dn:word-10", "  owl:sameAs dn:word-99", "native_cor_lexeme_or_sense_mismatch"),
            ("dannet_cor", "dn:sense-10 ,", "dn:sense-99 ,", "native_cor_lexeme_or_sense_mismatch"),
            ("dannet_cor", "lexinfo:partOfSpeech lexinfo:verb", "lexinfo:partOfSpeech lexinfo:noun", "native_cor_lexeme_or_sense_mismatch"),
            ("dannet_cor", "sove", "other-lemma", "native_cor_citation_identity_mismatch"),
        ]
        for key, before, after, reason in changes:
            with self.subTest(source=key, replacement=after):
                source = documents()
                source[key] = source[key].replace(before, after)
                with fixture(source) as fx:
                    self.assertEqual(row_for(fx.packet, "da")["hold_reason"], reason)
                    self.assertEqual(row_for(fx.packet, "da")["forms"], [])

    def test_missing_or_ambiguous_cor_bridges_and_owned_forms_are_holds(self):
        cases = {
            "missing_bridge": (lambda text: text.replace(COR_LINK, ""), "native_cor_bridge_missing"),
            "duplicate_bridge": (lambda text: COR_LINK + "\n" + text, "native_cor_bridge_ambiguous"),
            "missing_owned_form": (lambda text: text.replace(cor_form("COR.10.203", [("sover", "vb.præs.akt")]), ""),
                                   "native_cor_owned_form_missing_or_ambiguous"),
            "duplicate_owned_form": (lambda text: text + "\n" + cor_form("COR.10.203", [("other", "vb.præs.akt")]),
                                     "native_cor_owned_form_missing_or_ambiguous"),
            "duplicate_ownership": (lambda text: text.replace("ontolex:otherForm cor:COR.10.203", "ontolex:otherForm cor:COR.10.203 , cor:COR.10.203"),
                                    "native_cor_owned_forms_ambiguous"),
        }
        for name, (change, reason) in cases.items():
            with self.subTest(case=name):
                source = documents()
                source["dannet_cor"] = change(source["dannet_cor"])
                with fixture(source) as fx:
                    row = row_for(fx.packet, "da")
                    self.assertEqual(row["hold_reason"], reason)
                    self.assertEqual(row["missing_slots"], ["past", "present"])
                    native.validate_packet(fx.packet, fx.scope)

    def test_unowned_cor_forms_are_not_admitted_and_unpaired_literals_fail(self):
        source = documents()
        source["dannet_cor"] += "\n" + cor_form("COR.10.999", [("unowned", "vb.præt.akt")])
        with fixture(source) as fx:
            self.assertNotIn("unowned", {form["source_text"] for row in fx.packet["entries"] for form in row["forms"]})
            self.assertEqual(len(row_for(fx.packet, "da")["forms"]), 3)
        source = documents()
        source["dannet_cor"] = source["dannet_cor"].replace('"da-past-alt"@da', '"unpaired"@da')
        with self.assertRaisesRegex(ValueError, "alternatives and typed labels differ"):
            with fixture(source):
                pass

    def test_unsupported_finite_tags_do_not_become_active_slots(self):
        source = documents()
        source["saldo_morph"] = source["saldo_morph"].replace("pres ind aktiv", "pres ind s-form").replace("pret ind aktiv", "pret ind s-form")
        source["dannet_cor"] = source["dannet_cor"].replace("vb.præs.akt", "vb.præs.pass").replace("vb.præt.akt", "vb.præt.pass")
        with fixture(source) as fx:
            for row in fx.packet["entries"]:
                self.assertEqual(row["hold_reason"], "native_active_finite_slots_missing")
                self.assertEqual(row["forms"], [])
                self.assertEqual(row["missing_slots"], ["past", "present"])

    def test_one_missing_tense_preserves_the_other_supported_slot(self):
        source = documents()
        source["saldo_morph"] = source["saldo_morph"].replace("pret ind aktiv", "pret ind s-form")
        with fixture(source) as fx:
            row = row_for(fx.packet, "sv")
            self.assertIsNone(row["hold_reason"])
            self.assertEqual(row["missing_slots"], ["past"])
            self.assertEqual([(form["slot"], form["source_text"]) for form in row["forms"]], [("present", "sover")])

    def test_wrong_raw_file_hash_is_rejected_before_source_extraction(self):
        for source in native.SOURCE_SPECS:
            with self.subTest(source=source), fixture() as fx:
                fx.paths[source].write_bytes(fx.paths[source].read_bytes() + b"\n")
                with self.assertRaisesRegex(ValueError, "source SHA256 differs"):
                    native.build_packet(fx.scope, fx.paths)

    def test_unbound_selected_identity_and_snapshot_remain_explicit_holds(self):
        for field, value, reason in (
            ("source_lexeme_id", None, "selected_native_identity_incomplete"),
            ("source_sha256", "0" * 64, "selected_native_snapshot_not_supported"),
        ):
            with self.subTest(field=field), fixture() as fx:
                changed = copy.deepcopy(fx.entry)
                changed["evidence_refs"][0][field] = value
                _, _, scope = selected_state(changed)
                packet = native.build_packet(scope, fx.paths)
                row = row_for(packet, "sv")
                self.assertEqual(row["hold_reason"], reason)
                self.assertEqual(row["source_records"], {})
                self.assertEqual(native.validate_packet(packet, scope), packet["entries"])

    def test_packet_identity_evidence_counts_and_observation_tampering_fail(self):
        with fixture() as fx:
            mutations = {
                "scope": lambda p: p.update(scope_sha256="0" * 64),
                "evidence": lambda p: p.update(evidence_class="human_reviewed"),
                "source": lambda p: p["sources"]["saldo"].update(sha256="0" * 64),
                "claim": lambda p: p["limits"].update(target_forms_selected=True),
                "claim_false_as_zero": lambda p: p["limits"].update(target_forms_selected=0),
                "source_claim_false_as_zero": lambda p: p["limits"].update(source_morphology_attests_project_form=0),
                "portable_claim_false_as_zero": lambda p: p["limits"].update(portable_validation_proves_complete_source_lookup=0),
                "count": lambda p: p["counts"].update(unique_typed_forms=5),
                "count_int_as_equal_float": lambda p: p["counts"].update(unique_typed_forms=6.0),
                "count_zero_as_false": lambda p: p["counts"].update(source_hold_rows=False),
                "nested_count_int_as_equal_float": lambda p: p["counts"]["typed_forms_by_language"].update(sv=3.0),
                "entry": lambda p: row_for(p, "sv").update(selected_entry_sha256="0" * 64),
                "surface": lambda p: row_for(p, "sv")["forms"][0].update(source_text="invented"),
                "slot": lambda p: row_for(p, "sv")["forms"][0].update(slot="present"),
                "tag": lambda p: row_for(p, "sv")["forms"][0]["native_records"][0].update(source_tag="imper"),
                "sense": lambda p: row_for(p, "sv")["forms"][0]["native_records"][0].update(source_sense_id="sova..2"),
                "observation_evidence": lambda p: row_for(p, "da")["forms"][0]["native_records"][0].update(attests_project_form=True),
                "observation_false_as_zero": lambda p: row_for(p, "da")["forms"][0]["native_records"][0].update(attests_project_form=0),
                "outside_count_one_as_true": lambda p: row_for(p, "sv")["outside_scope"].update(imper=True),
                "duplicate_observation": lambda p: row_for(p, "sv")["forms"][0]["native_records"].append(copy.deepcopy(row_for(p, "sv")["forms"][0]["native_records"][0])),
            }
            for name, mutate in mutations.items():
                with self.subTest(mutation=name):
                    changed = copy.deepcopy(fx.packet)
                    mutate(changed)
                    with self.assertRaises(ValueError):
                        native.validate_packet(changed, fx.scope)

    def test_selected_sha_fields_require_strings_not_hash_shaped_numbers(self):
        with fixture() as fx:
            for field in ("selected_entry_sha256", "selected_input_ref"):
                with self.subTest(field=field):
                    scope = copy.deepcopy(fx.scope)
                    # str(value) is 64 valid hexadecimal characters, but a JSON
                    # number is not a SHA-256 string and must not be admitted.
                    value = int("1" * 64)
                    if field == "selected_input_ref":
                        scope[0][field]["sha256"] = value
                    else:
                        scope[0][field] = value
                    with self.assertRaises(ValueError):
                        native.build_packet(scope, fx.paths)
                    with self.assertRaises(ValueError):
                        native.validate_packet(fx.packet, scope)

    def test_rehashed_source_fragments_cannot_rebind_unchanged_observations(self):
        with fixture() as fx:
            for language, collection, field, before, after in (
                ("sv", "morphology", "xml", "dev-paradigm", "foreign-paradigm"),
                ("sv", "morphology", "xml", "pret ind aktiv", "imper"),
                ("da", "cor_lexemes", "text", "dn:sense-10", "dn:sense-99"),
                ("da", "cor_links", "text", "dn:word-10", "dn:word-99"),
            ):
                with self.subTest(language=language, field=before):
                    changed = copy.deepcopy(fx.packet)
                    fragment = row_for(changed, language)["source_records"][collection][0]
                    fragment[field] = fragment[field].replace(before, after)
                    fragment["record_sha256"] = native.digest(fragment[field].encode("utf-8"))
                    with self.assertRaises(ValueError):
                        native.validate_packet(changed, fx.scope)

    def test_existing_packet_rejects_latest_entry_or_input_drift(self):
        with fixture() as fx:
            for drift in ("target", "sense", "input_bytes"):
                with self.subTest(drift=drift):
                    current, hashes = copy.deepcopy(fx.current), dict(fx.hashes)
                    entry = current[fx.entry["candidate_id"]][0]
                    if drift == "target":
                        entry["project_inflection"].pop("past")
                    elif drift == "sense":
                        entry["evidence_refs"][0]["source_sense_id"] = "sova..2"
                    else:
                        hashes[INPUT_PATH] = "0" * 64
                    with self.assertRaises(bundle.BuildError):
                        bundle.sv_da_packet_mappings(fx.packet, PACKET_PATH, current, hashes)

    def test_rebound_packet_retains_sources_but_obeys_target_and_readiness_holds(self):
        for reason in ("target_slot_not_selected", "meaning_not_ready"):
            with self.subTest(reason=reason), fixture() as fx:
                changed = copy.deepcopy(fx.entry)
                if reason == "target_slot_not_selected":
                    changed.pop("project_inflection")
                else:
                    changed["successor_readiness"] = {"meaning": {"status": "provisional"}}
                current, hashes, scope = selected_state(changed)
                packet = native.build_packet(scope, fx.paths)
                hashes[PACKET_PATH] = bundle.digest(bundle.encoded(packet))
                mappings, withheld, summary = bundle.sv_da_packet_mappings(packet, PACKET_PATH, current, hashes)
                self.assertEqual(packet["counts"]["unique_typed_forms"], 6)
                self.assertEqual(mappings, [])
                self.assertEqual(len(withheld), 6)
                self.assertEqual({row["reason"] for row in withheld}, {reason})
                self.assertIsNone(summary["frame_eligibility"])

    def test_bundle_uses_latest_whole_record_and_does_not_infer_frames(self):
        with fixture() as fx:
            original = (INPUT_PATH, bundle.encoded([fx.entry]))
            changed = copy.deepcopy(fx.entry)
            changed["project_inflection"].pop("past")
            overlay = ("dev-newer.json", bundle.encoded([changed]))
            with self.assertRaises(bundle.BuildError):
                bundle.build_bundle([original, overlay, (PACKET_PATH, bundle.encoded(fx.packet))])
            _, _, scope = selected_state(changed, overlay[0])
            rebound = native.build_packet(scope, fx.paths)
            grammar = {"schema": bundle.GRAMMAR_SCHEMA, "syntax": {
                "main_clause": "finite verb second constituent (V2)",
                "main_negation": "ikke after finite; weak object pronoun before ikke",
                "yes_no_question": "finite verb before subject", "order": "SVO",
            }}
            result = bundle.build_bundle([original, overlay, (PACKET_PATH, bundle.encoded(rebound)),
                                          ("dev-grammar.json", bundle.encoded(grammar))])
            finite = [row for row in result["mappings"] if row["source_slot"] in {"present", "past"}]
            self.assertEqual({(row["source_language"], row["source_slot"], row["target_text"]) for row in finite},
                             {("sv", "present", "dev-present"), ("da", "present", "dev-present")})
            self.assertEqual(result["gaps"]["reasons"]["target_slot_not_selected"], 4)
            self.assertFalse(any(p["candidate_id"] == "usl02_core_sleep" for p in result["controlled_clauses"]["predicates"]))
            self.assertEqual(result["counts"]["superseded_rows"], 1)
            self.assertTrue(all(row["input_ref"]["path"] == overlay[0] for row in finite))
            self.assertTrue(all(row["evidence_class"] == "model_proposed" for row in finite))


if __name__ == "__main__":
    unittest.main()
