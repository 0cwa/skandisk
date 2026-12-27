#!/usr/bin/env python3
"""Regression checks for the checked-in v2 practice evidence."""
from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_practice_evidence as evidence


class PracticeEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = evidence.load_release()
        cls.feed = evidence.build(cls.rows)
        cls.entries = cls.feed["entries"]

    def test_exact_site_contract_and_checked_in_bytes(self):
        site = json.loads(evidence.DATA_OUT.read_bytes())
        self.assertEqual(self.feed.keys(), {"source_commit", "entries"})
        self.assertEqual(self.feed["source_commit"], site["source_commit"])
        self.assertEqual(len(self.entries), 3201)
        self.assertEqual(self.entries.keys(), {row["id"] for row in site["entries"]})
        self.assertTrue(self.entries.keys().isdisjoint(site["aliases"]))
        self.assertIn("nevne", self.entries[site["aliases"]["c_d56f9ad94d"]]["read"]["nb"])
        self.assertIn("igen", self.entries[site["aliases"]["c_125a7a241f"]]["read"]["sv"])
        for entry in self.entries.values():
            self.assertEqual(entry.keys(), {"hold", "native", "read", "write", "roles"})
            self.assertIsInstance(entry["hold"], bool)
            self.assertEqual(entry["roles"].keys(), {"en", "sv", "no", "da"})
            self.assertEqual(entry["native"].keys(), {"sv", "nb", "da"})
            for direction in ("read", "write"):
                self.assertEqual(entry[direction].keys(), {"en", "sv", "nb", "da"})
        self.assertEqual(evidence.render(self.feed), evidence.OUTPUT.read_bytes())

    def test_audit_union_retains_witnesses_but_no_generic_prompts(self):
        held = {cid for cid, e in self.entries.items() if e["hold"]}
        self.assertEqual(len(held), 20)
        self.assertEqual(held, evidence.ERRORS | evidence.BORDERLINE)
        self.assertEqual(evidence.ERRORS & evidence.BORDERLINE, {"c_370e164d84"})
        self.assertIn("c_c19c762330", held)  # missing causal reading
        self.assertIn("c_16e55dad42", held)  # borderline IPA
        for cid in held:
            for direction in ("read", "write"):
                self.assertFalse(any(self.entries[cid][direction].values()), cid)
        self.assertEqual(self.entries["c_370e164d84"]["native"]["nb"], ["lange", "rekke"])

    def test_only_direct_witnesses_and_no_ambiguous_production(self):
        self.assertEqual(self.entries["c_1bc7fdfc19"]["native"]["sv"], ["inte", "icke"])  # partial ej
        self.assertEqual(self.entries["c_70d2454610"]["native"]["da"], [])  # COR only
        self.assertEqual(self.entries["c_09c5aa3481"]["native"]["nb"], [])  # wrong POS
        self.assertEqual(self.entries["c_5e85a82c7e"]["native"]["nb"], [])  # missing sense
        for cid, lang, word in (
            ("c_ec85160ec5", "sv", "fin"),     # rival has a partial witness
            ("c_38f0e565c9", "da", "rengøre"),  # rival filtered for frequency
            ("c_84f7367e8c", "sv", "hålla"),   # missing promise sense
            ("c_ddc638d394", "nb", "sende"),   # missing pass sense
            ("c_438f443443", "nb", "rekke"),   # row and series
        ):
            self.assertIn(word, self.entries[cid]["native"][lang])
            self.assertNotIn(word, self.entries[cid]["write"][lang])
        self.assertEqual(self.entries["c_438f443443"]["write"]["nb"], ["rad"])

    def test_all_conflicts_retain_recipient_country_scope_and_exact_forms(self):
        for row in self.rows:
            roles = self.entries[row["id"]]["roles"]
            for recipient, notes in roles.items():
                self.assertEqual(notes, [
                    {"kind": c["kind"], "scope": c["scope"], "trigger": c["trigger_form"],
                     "where": c["confused_in"], "word": c["native_word"]}
                    for c in row["conflicts"] if recipient in c["audiences"]
                ], row["id"])
        breakfast = self.entries["c_61bb5c5552"]
        self.assertEqual(breakfast["read"]["da"], ["morgenmad"])
        self.assertEqual(breakfast["read"]["nb"], ["morgenmad", "frukost"])
        self.assertEqual(breakfast["write"]["nb"], ["frokost"])
        self.assertEqual(self.entries["c_417e17843b"]["read"]["sv"], [])
        self.assertEqual(self.entries["c_417e17843b"]["read"]["da"], ["by"])
        self.assertEqual(self.entries["c_b523742a2e"]["read"]["sv"], ["fastgøre"])  # all: feste

    def test_inflected_competitors_and_spelling_boundaries(self):
        surfaces, _ = evidence.indexes(self.rows)
        self.assertEqual(len(surfaces), 21094)
        self.assertEqual(sum(len(ids) > 1 for ids in surfaces.values()), 1950)
        self.assertEqual(surfaces["når"], {"c_02e66faa31", "c_daf3670df4", "c_c7ec1e4ffe"})
        self.assertEqual(self.entries["c_02e66faa31"]["read"]["nb"], [])
        self.assertEqual(self.entries["c_aac73fcfa7"]["read"]["sv"], ["måte"])  # not vis
        self.assertEqual(evidence.project_key("BÖKERNE"), "bøkerne")
        self.assertEqual(evidence.project_key("na\u030ar"), "når")
        self.assertEqual(evidence.project_key("ha\u0308r"), "hær")
        self.assertNotEqual(evidence.key("här"), evidence.key("hær"))
        self.assertNotEqual(evidence.project_key("når"), evidence.project_key("nar"))
        self.assertNotEqual(evidence.project_key("i dag"), evidence.project_key("idag"))

    def test_prompts_against_complete_compact_inventory(self):
        rows = json.loads(evidence.DATA_OUT.read_bytes())["entries"]
        surfaces, translations = defaultdict(set), defaultdict(set)
        for row in rows:
            for form in row["af"]:
                for word in (form["f"], form.get("o", form["f"]), *form["sl"].values()):
                    surfaces[evidence.project_key(word)].add(row["id"])
            for lang, words in row["ne"].items():
                for word in words:
                    translations[lang, evidence.key(word)].add(row["id"])

        for row in rows:
            cid = row["id"]
            entry = self.entries[cid]
            for lang, heads in entry["read"].items():
                audience = "no" if lang == "nb" else lang
                for head in heads:
                    self.assertIn(head, [form["f"] for form in row["af"]])
                    self.assertEqual(surfaces[evidence.project_key(head)], {cid})
                    self.assertFalse(any(
                        note["scope"] == "accepted" and note["trigger"] == head
                        and note["where"] in (audience, "all")
                        for note in entry["roles"][audience]
                    ), (cid, lang, head))
                if lang != "en":
                    if heads:
                        self.assertTrue(entry["native"][lang], (cid, lang))
                    for cue in entry["write"][lang]:
                        self.assertIn(cue, entry["native"][lang])
                        self.assertEqual(translations[lang, evidence.key(cue)], {cid})

    def test_english_cues_preserve_gloss_and_direction(self):
        self.assertEqual(self.entries["c_e50b00c360"]["write"]["en"], ["coffee"])
        self.assertEqual(self.entries["c_9b333fe90f"]["write"]["en"], ["hour"])
        self.assertEqual(self.entries["c_9b333fe90f"]["read"]["en"], [])  # time
        for cid in ("c_c0d386cfa2", "c_a0884800f9", "c_f727516668", "c_516cafb4bf"):
            # book vs book, reserve / sleep (noun and verb) / qualified drive / time vs time, occasion
            self.assertEqual(self.entries[cid]["write"]["en"], [])
        for row in self.rows:
            cues = self.entries[row["id"]]["write"]["en"]
            if cues:
                self.assertEqual(cues, [row["meaning_en"]])

    def test_directional_concept_counts(self):
        for lang, read, write in (("en", 1397, 1527), ("sv", 2569, 2719),
                                  ("nb", 2561, 2566), ("da", 2271, 2321)):
            for direction, count in (("read", read), ("write", write)):
                self.assertEqual(sum(bool(e[direction][lang]) for e in self.entries.values()),
                                 count, (lang, direction))


if __name__ == "__main__":
    unittest.main()
