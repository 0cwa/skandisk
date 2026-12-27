# Project state

The learner site, v2 dictionary, v2 grammar course, v2 pronunciation guide, and v2 translator can be built locally from this repo, and the live site is deployed at [skandisk.org](https://skandisk.org/).

## Live Skandisk v2 release

- **v2 Dictionary** (`learner-site/dictionary.html`, `learner-site/data/v2-dictionary.json`, `learner-site/downloads/v2/`): 3,201 canonical concepts covering 3,226 source concept IDs via 25 aliases (3,785 accepted forms; 2,859 / 89.3% `shared`; 27 `check`; 27,673 nonblank inflections / 0% null cells, including `singular_only`, `non_gradable`, and singular `indefinite_article` `en`/`et`; 0 missing IPA; 604 entries with 763 speaker-specific conflict notes), exported from `0cwa/universal-skandinavian` (`v2/release/` @ `fa73cad`). Round 12 same-sample audit sequence after fixes: initial blind review `22/200` (11.0%) → 1st recheck `13/200` (6.5%) → 2nd recheck `4/200` (2.0%) → final independent blind recheck `9/200` (4.5%, GPT-6.3 Astra, 12 borderline observations logged separately); all checks in this sequence used the same 200-entry sample and measure residual issues in that sample only, not fresh validation or a dictionary-wide error rate.
- **v2 Anki deck & Piper TTS audio** (`learner-site/downloads/v2/skandisk-v2.apkg`, `learner-site/media/v2/`): 3,201 citation-word MP3 clips rendered directly from v2 IPA using Piper Norwegian Talesyntese medium, embedded in the v2 Anki deck (with alternative-form IPAs shown in inflection sections, bumped `NOTE_UPDATED` for in-place `"if newer"` upgrades, and a non-destructive `-is:suspended (...)` retired-alias suspension guide) and playable inline across the dictionary and pronunciation guide.
- **v2 Grammar course, pronunciation guide & translator** (`learner-site/lessons-v2.json`, `learner-site/data/v2-pronunciation.json`, `learner-site/data/v2-translation.json`, `learner-site/v2-translator.js`): 14 v2 lessons aligned to the dictionary paradigms (`nul`, `tjugo to`, article `et` vs numeral `ett`, `singular_only` and `non_gradable` exceptions), 6 v2 phonology rules + 33 IPA phoneme guides, and v2-backed lexical lookup (76,544 inflected mappings) + controlled Scandinavian clause translation with `å æ ø` / `å ä ö` output toggle.
- **Complete 5-locale localization & regression guards** (`learner-site/locales/catalog.json`, `learner-site/locales/lessons/skandisk-v2/`, `learner-site/locales/v2-pronunciation/`, `scripts/test_v2_localization_completeness.py`, `scripts/browser_translation_smoke.cjs`): 560/560 UI keys across English, Swedish, Danish, Norwegian Bokmål, and Skandisk (`project` / `x-skandisk`), all 14 v2 lessons and 33 IPA guides translated with 0 nulls, localized `dictionary.{sv,da,nb,project}.html` share pages, versioned `?v=` asset URLs, and CI + Playwright checks guarding against untranslated Skandisk UI or content.

Entries, IPA targets, and Piper TTS audio remain `model_proposed` drafts and have not yet been validated by native listeners.

## Preserved legacy archives & upstream pipeline

The legacy 0.4 successor preview (2,008 entries, Anki upgrade decks, Piper reference voice clips) and frozen 418-mapping translation bundle remain intact for backwards compatibility.

Summary evaluation files live under `artifacts/v11/coverage/frequency_fresh_heldout_receipt_v0_1/`. Raw source corpora and the internal dictionary build pipeline live in [`0cwa/universal-skandinavian`](https://github.com/0cwa/universal-skandinavian) (with v2 polish from `#127` / `#128` incorporated via PRs `#132` and `#133`).
