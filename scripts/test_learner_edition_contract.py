#!/usr/bin/env python3
"""Check the public canonical-edition binding using a metadata-only fixture."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LearnerEditionContractTests(unittest.TestCase):
    def test_public_curriculum_projection_preserves_public_rows_and_allowlists_routes(self):
        import json
        from project_learner_edition import project_curriculum

        source = json.loads((ROOT / "learner-site/data/curriculum.json").read_text("utf-8"))
        source.update({
            "preview_id": "fixture-preview",
            "recommended_meaning_preview": True,
            "publication": {"deployed": False},
            "source_curriculum": {"private_path": "/home/private/source-curriculum.json"},
            "language_batch_decisions": {"private_decision": "do not copy"},
            "cache": {"heldout": ["private fixture"]},
        })
        entry = next(row for row in source["entries"] if row["form"] == "barn")
        uib_reference = {"resource_id": "uib_nb_lemma", "country": "nb", "sense_id": "sense-89123",
                         "source_sha256": "f" * 64, "article_source_sha256": "e" * 64,
                         "selected": True, "evidence_class": "source_attested",
                         "evidence_role": "new exact source witness"}
        entry.update({
            "held_status": "under_review",
            "legacy_candidate_id": "legacy-id-fixture",
            "inventory_reference_id": "inventory-ref-fixture",
            "meaning_review_refs": ["bmdef:4546:2", uib_reference, "private-note:fixture", "artifacts/private/matched-record.json"],
            "evidence_refs": [{"source": "DanNet", "country": "da", "sense_id": "sense-21005186",
                               "source_id": "private-note", "relation_to_intent": "private review rationale",
                               "source_snapshot_sha256": "a" * 64, "relation": "model_proposed_replacement",
                               "selection_status": "model_proposed", "evidence_class": "model_proposed",
                               "evidence_role": "new exact source witness",
                               "attests_project_form": False},
                              {"source": "private-source", "country": "da", "sense_id": "private-sense"},
                              {"source": "Bokmålsordboka", "country": "nb", "source_sha256": "d" * 64,
                               "source_sense_id": "sense-12345", "selected": False,
                               "evidence_class": "source_attested"}, uib_reference],
            "cautions": ["Keep this learner note", "heldout_frozen_pronunciation_calibration_transfer",
                         "native_synonym_heldout_frozen_calibration_transfer",
                         "independently_agreed_native_model_semantics",
                         "proxy_scores_not_listener_measurements"],
            "successor_readiness": {"meaning": {"status": "model_proposed", "evidence_class": "model_proposed",
                                                 "private_reason": "must not pass"},
                                    "audio": {"status": "selected_for_unpublished_preview"},
                                    "private_area": {"status": "usable"}},
            "pronunciation_status": "synthetic_approximation_unverified",
            "audio_filename": "fixture.wav",
            "audio_url": "./media/fixture.wav",
            "example": "public fixture example", "example_translation": "fixture translation",
            "example_evidence_class": "model_proposed",
            "prerequisite_lessons": ["simple-clauses", "missing-lesson", "private/path"],
            "selected_source_basis": {"private_source_record": {"complete": True}},
            "whole_historical_record": {"form": "private historical form", "all_fields": "removed"},
            "heldout_cautions": ["private heldout note"],
            "language_batch_report": {"path": "language-batch-report.json"},
            "private_audit": {"decision": "do not copy"},
            "historical_selected_senses": {"sv": "barn..2", "da": "private-sense-label",
                                            "nb": {"whole": "record"},
                                            "private_country": "private-ref"},
            "selected_sense_sv": "private-sense-label",
            "selected_sense_da": "sense-12345-67890",
            "selected_sense_nb": "sense-12345-i67890",
            "related_candidates": [{"candidate_id": "usl1234567890", "review_status": "candidate_needs_review",
                                    "relation_to_intent": "Exact retrieval hit only; semantic equivalence and replacement are not adjudicated.",
                                    "english_gloss": "fixture alternative gloss", "candidate_sha256": "b" * 64}],
            "project_inflection": {"past": "fixture-past", "basis": "private source basis"},
            "form_aliases": [{"form": "fixture-alias", "label": "learner-visible",
                              "searchable": True, "source_refs": [{"whole": "record"}]}],
        })
        original = json.dumps(source, sort_keys=True)
        metadata = {
            "schema": "fixture-schema",
            "edition": "fixture-edition",
            "edition_id": "fixture-edition-id",
            "edition_label": "Public fixture edition",
            "lessons_path": "./lessons.json",
            "lineage_path": "./data/lineage.json",
        }
        downloads = {
            "fresh_apkg": "./downloads/fixture-fresh.apkg",
            "upgrade_apkg": "./downloads/fixture-historic-upgrade.apkg",
            "tsv": "./downloads/fixture-full.tsv",
            "readme": "./downloads/README.txt",
            "manifest": "./downloads/manifest.json",
            "attribution": "./downloads/SOURCE_ATTRIBUTION.md",
        }
        projected = project_curriculum(source, metadata=metadata, downloads=downloads,
                                        available_audio_assets={"fixture.wav"},
                                        available_lesson_ids={"simple-clauses"})
        projected_entry = next(row for row in projected["entries"] if row["form"] == "barn")
        self.assertEqual(projected_entry["candidate_id"], entry["candidate_id"])
        self.assertEqual(projected_entry["form"], "barn")
        self.assertEqual(projected_entry["english_gloss"], entry["english_gloss"])
        self.assertEqual(projected_entry["semantic_evidence_class"], "model_proposed")
        self.assertEqual(projected_entry["held_status"], "under_review")
        self.assertEqual(projected_entry["legacy_candidate_id"], "legacy-id-fixture")
        self.assertEqual(projected_entry["inventory_reference_id"], "inventory-ref-fixture")
        self.assertEqual(projected_entry["evidence_refs"], [{"source": "DanNet", "source_alias": "dannet", "country": "da",
                                                              "sense_id": "sense-21005186",
                                                              "source_snapshot_sha256": "a" * 64,
                                                              "relation": "model_proposed_replacement",
                                                              "selection_status": "model_proposed",
                                                              "evidence_class": "model_proposed",
                                                              "reference_role": "exact_source_witness",
                                                              "attests_project_form": False,
                                                              "source_scopes": ["entry_evidence"]},
                                                             {"source": "Bokmålsordboka", "source_alias": "bokmålsordboka",
                                                              "country": "nb", "sense_id": "sense-12345",
                                                              "source_snapshot_sha256": "d" * 64,
                                                              "relation": "alternative", "selection_status": "alternative",
                                                              "evidence_class": "source_attested",
                                                              "source_scopes": ["entry_evidence"]},
                                                             {"source": "UiB Norwegian lemma", "source_alias": "uib_nb_lemma",
                                                              "country": "nb", "source_snapshot_sha256": "f" * 64,
                                                              "article_source_sha256": "e" * 64,
                                                              "sense_id": "sense-89123", "relation": "selected",
                                                              "selection_status": "selected",
                                                              "evidence_class": "source_attested",
                                                              "reference_role": "exact_source_witness",
                                                              "source_scopes": ["entry_evidence", "meaning_review"]},
                                                             {"sense_id": "bmdef:4546:2",
                                                              "source_scopes": ["meaning_review"]}])
        self.assertEqual(projected_entry["source_reference_omissions"],
                         {"untyped_reference_withheld": 2, "unscoped_reference_withheld": 0})
        self.assertEqual(projected_entry["cautions"], ["Keep this learner note",
                                                        "pronunciation evidence is limited",
                                                        "native synonym evidence is limited",
                                                        "Independent models agreed on this proposed meaning.",
                                                        "Pronunciation scores come from automated checks. Listener measurements are unavailable for this draft."])
        self.assertEqual(projected_entry["successor_readiness"],
                         {"meaning": {"status": "model_proposed", "evidence_class": "model_proposed"}})
        self.assertEqual(projected_entry["pronunciation_status"], "synthetic_approximation_unverified")
        self.assertEqual(projected_entry["audio_filename"], "fixture.wav")
        self.assertEqual(projected_entry["audio_url"], "./media/fixture.wav")
        self.assertEqual(projected_entry["example"], "public fixture example")
        self.assertEqual(projected_entry["prerequisite_lessons"], ["simple-clauses"])
        self.assertEqual(projected_entry["unmatched_prerequisite_lessons"], ["missing-lesson"])
        self.assertEqual(projected_entry["unmatched_prerequisite_lesson_count"], 1)
        self.assertNotIn("meaning_review_refs", projected_entry)
        self.assertEqual(projected_entry["historical_selected_senses"], {"sv": "barn..2"})
        self.assertNotIn("selected_sense_sv", projected_entry)
        self.assertEqual(projected_entry["selected_sense_da"], "sense-12345-67890")
        self.assertEqual(projected_entry["selected_sense_nb"], "sense-12345-i67890")
        self.assertEqual(projected_entry["related_candidates"], [{
            "candidate_id": "usl1234567890", "review_status": "candidate_needs_review",
            "relation": "unresolved_retrieval_match",
            "reason": "Retrieval match only; equivalence and replacement remain unreviewed.",
        }])
        self.assertEqual(projected_entry["project_inflection"], {"past": "fixture-past"})
        self.assertEqual(projected_entry["form_aliases"], [{"form": "fixture-alias", "label": "learner-visible",
                                                             "searchable": True}])
        self.assertNotIn("selected_source_basis", projected_entry)
        self.assertNotIn("whole_historical_record", projected_entry)
        self.assertNotIn("heldout_cautions", projected_entry)
        self.assertNotIn("language_batch_report", projected_entry)
        self.assertNotIn("private_audit", projected_entry)
        self.assertEqual(set(projected), {"schema", "edition", "edition_id", "edition_label", "edition_status",
                                          "edition_binding", "release_status", "selection_status", "lessons_path", "lineage_path",
                                          "progress_migration_from", "downloads", "counts", "entries"})
        self.assertEqual(projected["release_status"], "preview")
        self.assertEqual(projected["selection_status"], "model_proposed")
        self.assertNotIn("note_guid", projected_entry)
        self.assertNotIn("inventory_origin", projected_entry)
        self.assertNotIn("selected_source_basis", projected_entry)
        self.assertNotIn("publication", projected)
        self.assertEqual(len(projected["entries"]), len(source["entries"]))
        self.assertEqual(projected["counts"]["total"], source["counts"]["total"])
        self.assertNotIn("semantically_verified", projected["counts"])
        self.assertEqual(projected["downloads"], downloads)
        self.assertEqual(projected["edition_status"], "preview")
        self.assertEqual(projected["edition_binding"], "successor")
        self.assertEqual(projected["progress_migration_from"], ["uscan-historical-v1-learning-v1"])
        self.assertNotIn("preview_id", projected)
        self.assertNotIn("recommended_meaning_preview", projected)
        self.assertNotIn("publication", projected)
        self.assertNotIn("source_curriculum", projected)
        self.assertNotIn("language_batch_decisions", projected)
        self.assertNotIn("cache", projected)
        serialized = json.dumps(projected, sort_keys=True).lower()
        for forbidden in ("private historical form", "private source record", "do not copy",
                          "language-batch-report.json", "heldout_calibration_transfer",
                          "selected_source_basis", "private_path"):
            self.assertNotIn(forbidden, serialized)
        self.assertEqual(json.dumps(source, sort_keys=True), original)
        with self.assertRaisesRegex(ValueError, "traverse"):
            project_curriculum(source, metadata=metadata,
                               downloads={**downloads, "readme": "./downloads/../../private.txt"})
        with self.assertRaisesRegex(ValueError, "unsupported"):
            project_curriculum(source, metadata=metadata,
                               downloads={**downloads, "raw_source": "./downloads/raw.json"})
        with self.assertRaisesRegex(ValueError, "lesson path"):
            project_curriculum(source, metadata={**metadata, "lessons_path": "https://example.invalid/lesson.json"},
                               downloads=downloads)
        with self.assertRaisesRegex(ValueError, "verified manifest"):
            project_curriculum(source, metadata=metadata,
                               downloads={**downloads, "frequency_preview_upgrade_apkg": "./downloads/optional.apkg"})
        with self.assertRaisesRegex(ValueError, "verified manifest"):
            project_curriculum(source, metadata=metadata,
                               downloads={**downloads, "frequency_preview_upgrade_apkg": "./downloads/optional.apkg"},
                               manifest_paths={"frequency_preview_upgrade_apkg": "./downloads/different.apkg"})
        projected_with_optional = project_curriculum(
            source, metadata=metadata,
            downloads={**downloads, "frequency_preview_upgrade_apkg": "./downloads/optional.apkg"},
            manifest_paths={"frequency_preview_upgrade_apkg": "./downloads/optional.apkg"})
        self.assertEqual(projected_with_optional["downloads"]["frequency_preview_upgrade_apkg"],
                         "./downloads/optional.apkg")

    def test_public_lineage_projection_keeps_only_unresolved_identity_links(self):
        from project_learner_edition import project_lineage

        historical = [{
            "historical_record": {"candidate_id": f"old-entry-{index}", "form": "private historical form",
                                  "note_guid": f"oldguid{index:03d}", "raw_record": {"private": True}},
            "relation": "model_proposed_replacement",
            "replacement_candidate_id": f"active-entry-{index}",
            "replacement_note_guid": f"newguid{index:03d}",
        } for index in range(20)]
        source = {
            "historical_unresolved": historical,
            "ambiguous_lineage": [{"historical_candidate_id": "historical-day",
                                   "candidate_ids": ["active-day-a", "active-day-b"],
                                   "relation": "unresolved_split_or_extension",
                                   "source_records": ["do not copy"]}],
        }
        source["historical_unresolved"][0]["replacement_note_guid"] = "guid+<91"
        active_ids = {f"active-entry-{index}" for index in range(20)} | {"active-day-a", "active-day-b"}
        active_guids = {f"newguid{index:03d}" for index in range(1, 20)} | {"guid+<91"}
        projected = project_lineage(source, active_candidate_ids=active_ids, active_note_guids=active_guids)
        self.assertEqual(projected["counts"], {"historical_unresolved": 20, "ambiguous_relations": 1})
        self.assertEqual(projected["historical_unresolved"][0], {
            "historical_candidate_id": "old-entry-0", "status": "unresolved",
            "relation": "model_proposed_replacement", "replacement_candidate_id": "active-entry-0",
            "hold_reason": "Historical identity remains unresolved; the model-proposed replacement requires separate review.",
            "replacement_note_guid": "guid+<91",
        })
        self.assertEqual(projected["ambiguous_lineage"][0]["candidate_ids"], ["active-day-a", "active-day-b"])
        serialized = json.dumps(projected)
        self.assertNotIn("private historical form", serialized)
        self.assertNotIn("raw_record", serialized)
        self.assertNotIn("source_records", serialized)
        collision = json.loads(json.dumps(source))
        collision["historical_unresolved"][1]["replacement_note_guid"] = "newguid000"
        with self.assertRaisesRegex(ValueError, "absent or duplicated"):
            project_lineage(collision, active_candidate_ids=active_ids, active_note_guids=active_guids)

    def test_fixture_binding_routes_and_progress_migration(self):
        self.assertIsNotNone(shutil.which("node"), "Node.js is required; CI provisions Node 22.")
        source = r'''
const assert = require('node:assert/strict');
const api = require('./learner-site/edition-contract.js');
const fixture = {
  edition_status: 'preview',
  edition_binding: 'successor',
  edition_id: 'fixture-edition-id',
  downloads: {
    fresh_apkg: './downloads/fixture-fresh.apkg',
    upgrade_apkg: './downloads/fixture-upgrade.apkg',
    tsv: './downloads/fixture.tsv',
    readme: './downloads/README.txt',
    manifest: './downloads/manifest.json',
    external: 'https://example.invalid/package.apkg',
    absolute: '/outside/package.apkg',
    traversal: './downloads/../../private.apkg',
  },
  progress_migration_from: ['uscan-historical-v1-learning-v1', 'invalid-key',
    'uscan-historical-v1-learning-v1'],
};
assert.equal(api.isSuccessorEdition(fixture), true);
assert.equal(api.isSuccessorEdition({...fixture, edition_id: ''}), false);
assert.equal(api.isSuccessorEdition({...fixture, edition_binding: ''}), false);
assert.deepEqual(api.successorDownloads(fixture), {
  fresh_apkg: './downloads/fixture-fresh.apkg',
  upgrade_apkg: './downloads/fixture-upgrade.apkg',
  tsv: './downloads/fixture.tsv',
  readme: './downloads/README.txt',
  manifest: './downloads/manifest.json',
});
assert.deepEqual(api.progressMigrationKeys(fixture), ['uscan-historical-v1-learning-v1']);
assert.deepEqual(api.progressMigrationKeys({...fixture, edition_binding: ''}), []);
        const optional = api.successorDownloads({...fixture, downloads:{
          frequency_preview_upgrade_apkg:'./downloads/fixture-prior-preview.apkg'
        }});
        assert.deepEqual(optional, {frequency_preview_upgrade_apkg:'./downloads/fixture-prior-preview.apkg'});
console.log('successor preview contract assertions passed');
'''
        result = subprocess.run(["node", "-e", source], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("successor preview contract assertions passed", result.stdout)

    def test_app_uses_metadata_routes_and_isolated_progress_key(self):
        app = (ROOT / "learner-site/app.js").read_text("utf-8")
        html = (ROOT / "learner-site/index.html").read_text("utf-8")
        self.assertLess(html.index("./localization.js"), html.index("./app.js"))
        self.assertLess(html.index("./edition-contract.js"), html.index("./app.js"))
        self.assertIn("successorDownloads()[key === 'apkg' ? 'fresh_apkg' : key]", app)
        self.assertIn("const manifestUrl = successorEdition() ? successorDownloads().manifest", app)
        self.assertNotIn("successorDownloads()[key === 'apkg' ? 'fresh_apkg' : key] ||", app)
        self.assertIn("['fresh_apkg', 'downloads.freshDeck', 'New Anki deck'", app)
        self.assertIn("['upgrade_apkg', 'downloads.upgradeDeck', 'Upgrade existing deck'", app)
        self.assertIn("['frequency_preview_upgrade_apkg', 'downloads.frequencyUpgradeDeck'", app)
        self.assertIn("if (successorEdition() && !progressMigrationComplete)", app)
        self.assertIn("existing.migrationComplete === true", app)
        self.assertIn("localStorage.getItem(source)", app)
        self.assertIn("uscan-' + (state.curriculum.edition_id || state.curriculum.edition)", app)
        self.assertIn("state.lessonMeta.edition === 'historical-v1.0-experimental-teaching'", app)
        self.assertIn("state.lessonMeta.edition === 'machine-recommended-0.2' || successorEdition()", app)



if __name__ == "__main__":
    unittest.main()
