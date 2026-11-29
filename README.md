# Skandisk

An experimental, machine-derived shared Scandinavian language for first-exposure reading and listening by Swedish, Danish and Norwegian speakers. Its forms and meanings are chosen from native lexical and pronunciation sources. No comprehension measurements or optimality claims are made.

This snapshot contains the learner preview, the controlled translation interface, the pinned inputs needed to reproduce the translation bundle, and three aggregate evaluation receipts. See [project status](PROJECT_STATE.md) and [source attribution](learner-site/downloads/SOURCE_ATTRIBUTION.md).

## Build the local preview

Use Python 3.13 and Node.js 22.

```sh
python implementation/uscan_translation_bundle_v11.py --verify
python scripts/build_translation_site.py --base-site learner-site --output work/translated
python scripts/build_translation_site.py --verify work/translated
python implementation/uscan_skandisk_presentation_v11.py --source-site work/translated --output work/skandisk
python implementation/uscan_skandisk_presentation_v11.py --source-site work/translated --verify work/skandisk
python -m http.server --directory work/skandisk
```

The preview includes 1,853 entries and an Anki preview download. The translation layer provides machine drafts in a limited set of sentence frames. It preserves unmatched clauses and shows separate lexical suggestions.

The [browser workflow](.github/workflows/translation-browser.yml) exercises the built site. Third-party source materials retain their stated terms. A project-wide license has not been selected.
