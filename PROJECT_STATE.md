# Project state

The learner site, v2 dictionary, v2 grammar course, v2 pronunciation guide, and v2 translator can be built locally from this repo, and the live site is deployed at [skandisk.org](https://skandisk.org/).

## Live Skandisk v2 release

- **v2 Dictionary** (`learner-site/dictionary.html`, `learner-site/data/v2-dictionary.json`, `learner-site/downloads/v2/`): 3,226 concepts exported from `0cwa/universal-skandinavian` (`v2/release/` @ `0dfdede`): 2,872 (89.0%) `shared`, 98.0% top-100 everyday coverage, 0% missing inflections or IPA, equal `å æ ø` / `å ä ö` orthography support, structured false-friend/homograph conflict notes for English, Danish, Swedish, and Norwegian speakers, and a passing Round 8 independent blind recheck (5/200 = 2.5%, Claude Opus 5.6).
- **v2 Anki deck & Piper TTS audio** (`learner-site/downloads/v2/skandisk-v2.apkg`, `learner-site/media/v2/`): 3,226 citation-word MP3 clips rendered directly from v2 IPA using Piper Norwegian Talesyntese medium, embedded in the v2 Anki deck and playable inline across the dictionary and pronunciation guide.
- **v2 Grammar course, pronunciation guide & translator** (`learner-site/lessons-v2.json`, `learner-site/data/v2-pronunciation.json`, `learner-site/data/v2-translation.json`, `learner-site/v2-translator.js`): 14 v2 lessons, 6 v2 phonology rules + 33 IPA phoneme guides, and v2-backed lexical lookup + controlled Scandinavian clause translation with `å æ ø` / `å ä ö` output toggle.
- **Complete 5-locale localization & regression guards** (`learner-site/locales/catalog.json`, `learner-site/locales/lessons/skandisk-v2/`, `learner-site/locales/v2-pronunciation/`, `scripts/test_v2_localization_completeness.py`, `scripts/browser_translation_smoke.cjs`): 518/518 UI keys across English, Swedish, Danish, Norwegian Bokmål, and Skandisk (`project` / `x-skandisk`), all 14 v2 lessons and 33 IPA guides translated with 0 nulls, localized `dictionary.{sv,da,nb,project}.html` share pages, and CI + Playwright checks guarding against untranslated Skandisk UI or content.

Entries, IPA targets, and Piper TTS audio remain `model_proposed` drafts and have not yet been validated by native listeners.

## Preserved legacy archives & upstream pipeline

The legacy 0.4 successor preview (2,008 entries, Anki upgrade decks, Piper reference voice clips) and frozen 418-mapping translation bundle remain intact for backwards compatibility.

Summary evaluation files live under `artifacts/v11/coverage/frequency_fresh_heldout_receipt_v0_1/`. Raw source corpora, the internal build pipeline, and upcoming v2 dictionary polish (`#127`, `#128`) live in [`0cwa/universal-skandinavian`](https://github.com/0cwa/universal-skandinavian).
