<p align="center">
  <img src="./learner-site/media/skandisk-emblem.svg" width="88" height="88" alt="Skandisk emblem">
</p>

<h1 align="center">Skandisk</h1>

<p align="center">
  <strong><a href="https://skandisk.org/">Explore Skandisk at skandisk.org →</a></strong>
</p>

<p align="center">
  <strong><a href="https://link.sable.moe/#/%23skandisk%3Aworldethicaldataforum.org">Join the Skandisk conversation on Matrix →</a></strong>
</p>

An experimental, machine-derived shared Scandinavian language for first-exposure reading and listening by Swedish, Danish and Norwegian speakers. Its forms and meanings are chosen from native lexical and pronunciation sources. No comprehension measurements or optimality claims are made.

[![Skandisk learning guide with its atlas-inspired design and a vocabulary card for ni, the plural you](.github/images/skandisk-learning-guide.webp)](https://skandisk.org/)

## Try Skandisk

- **[Take your first lesson](https://skandisk.org/#learn/first-words)** and practice words for talking about people with examples, audio, and a quick quiz.
- **[Browse the wordlist](https://skandisk.org/#words)** for meanings, grammar notes, and source references.
- **[Listen to pronunciation drafts](https://skandisk.org/#pronunciation)** and compare synthetic recordings in Swedish, Danish, and Norwegian Bokmål.
- **[Download Anki flashcards](https://skandisk.org/#downloads)** for offline study or get the wordlist as a TSV.
- **[Try the translator](https://skandisk.org/translation.html)** on a small set of supported sentence patterns.

Try *sove* (“to sleep”) in the [verb lesson](https://skandisk.org/#learn/verbs-time). Open the word details and compare the source forms for that meaning.

| Skandisk | Swedish | Danish | Norwegian Bokmål |
| --- | --- | --- | --- |
| **sove** | sova | sove | sove |

## About this repository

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
