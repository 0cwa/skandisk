<p align="center">
  <img src="./learner-site/media/skandisk-emblem.svg" width="88" height="88" alt="Skandisk emblem">
</p>

<h1 align="center">Skandisk</h1>

<p align="center">
  <strong><a href="https://skandisk.org/">Visit skandisk.org →</a></strong>
</p>

<p align="center">
  <strong><a href="https://link.sable.moe/#/%23skandisk%3Aworldethicaldataforum.org">Join the Matrix chat →</a></strong>
</p>

<p align="center">
  <strong><a href="https://signal.group/#CjQKICGMGu_AxuyjhJ1YlZSdOzc7raB5SyDjhheX-iyTV3_jEhCnAlpN9yuAZUtppQwJyreT">Join the Signal group →</a></strong>
</p>

Skandisk is an experimental, automated draft of a shared Scandinavian language built from Swedish, Danish, and Norwegian dictionaries and pronunciation data. Meanings, IPA, and synthetic TTS audio have not yet been validated by native listeners, and no comprehension or optimality measurements have been made.

[![Skandisk learning guide showing a vocabulary card for ni, the plural you](.github/images/skandisk-learning-guide.webp)](https://skandisk.org/)

## Try it

- **[Practice](https://skandisk.org/practice/)** — start a conversation, listen and write a reply. See the [learner app guide](docs/learner-app.md) for course choices, offline use and backups.
- **[v2 Dictionary](https://skandisk.org/dictionary.html)** — 3,201 concepts (covering 3,226 source IDs via 25 aliases; 89.3% shared, 27,673 nonblank inflections / 0% empty cells, Round 12 same-sample recheck sequence 22/200 → 13/200 → 4/200 → 9/200 with 12 borderline observations — residual issues in that sample only, not a dictionary-wide error rate) with `å æ ø` / `å ä ö` toggle and tailored false-friend warnings for English, Danish, Swedish, and Norwegian speakers.
- **[First lesson](https://skandisk.org/#learn/first-words)** — pronouns, examples, audio, and a short quiz.
- **[Wordlist (0.4)](https://skandisk.org/#words)** — legacy 2,008-entry preview linked to Anki decks and Piper TTS audio.
- **[Pronunciation](https://skandisk.org/#pronunciation)** — draft IPA sound guide and synthetic text-to-speech clips in Swedish, Danish (noncommercial research comparison), and Norwegian voices.
- **[Anki decks](https://skandisk.org/#downloads)** — offline flashcards and the raw `.tsv` wordlist.
- **[Translator](https://skandisk.org/translation.html)** — word lookup plus a few basic sentence patterns.

For a quick example, open *sove* ("to sleep") in the [verb lesson](https://skandisk.org/#learn/verbs-time) to compare the source forms side by side:

| Skandisk | Swedish | Danish | Norwegian Bokmål |
| --- | --- | --- | --- |
| **sove** | sova | sove | sove |

## What's in this repo

The learner site, the translator, the data files needed to build and verify the translation bundle, and summary evaluation files. See [PROJECT_STATE.md](PROJECT_STATE.md) for current status and [SOURCE_ATTRIBUTION.md](learner-site/downloads/SOURCE_ATTRIBUTION.md) for dictionary credits and licenses.

## Build locally

Requires Python 3.13 and Node.js 22.

```sh
python implementation/uscan_translation_bundle_v11.py --verify
python scripts/build_translation_site.py --base-site learner-site --output work/translated
python scripts/build_translation_site.py --verify work/translated
python implementation/uscan_skandisk_presentation_v11.py --source-site work/translated --output work/skandisk
python implementation/uscan_skandisk_presentation_v11.py --source-site work/translated --verify work/skandisk
python -m http.server --directory work/skandisk
```

This local build includes 1,853 baseline entries and an Anki deck (the live site at skandisk.org layers the 2,008-entry successor preview on top — see `.github/workflows/deploy-pages.yml`). The rule-based translator handles word lookup and a small set of sentence patterns, leaving unsupported sentences as typed; the hosted browser neural pilot is opt-in and experimental.

Browser checks live in [.github/workflows/translation-browser.yml](.github/workflows/translation-browser.yml).

## Licensing

See [LICENSE](LICENSE) and [SOURCE_ATTRIBUTION.md](learner-site/downloads/SOURCE_ATTRIBUTION.md) for full split terms:

- Original code, build scripts, and site templates in this repository are under the **MIT License**.
- Adapted lexical compilations and wordlists are under **CC BY-SA 4.0** (due to DanNet and `wordfreq` ShareAlike terms), while upstream dictionaries retain their original licenses (`CC BY 4.0`, `CC0 1.0`, `GPL-2.0`/`GPL-3.0`).
- Vendored Bergamot (`learner-site/bergamot/`) is under **MPL-2.0**; Piper TTS is **GPL-3.0-or-later**; Danish Piper comparison audio uses a **research-only noncommercial Lessac base** (Blizzard 2013 terms).
- The opt-in `2026-12-01` browser neural pilot (`learner-site/data/translation-beta-model/*`) is an unattributed experimental diagnostic checkpoint pending replacement.
