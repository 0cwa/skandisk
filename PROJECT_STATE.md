# Project state

The learner site, v2 dictionary, and translator can be built locally from this repo, and the live site is at [skandisk.org](https://skandisk.org/).

The **Skandisk v2 dictionary** (`learner-site/dictionary.html`, `learner-site/data/v2-dictionary.json`, `learner-site/downloads/v2/`) publishes 3,225 concepts exported from `0cwa/universal-skandinavian` (`v2/release/` @ `ca595a6`): 2,859 (88.7%) `shared`, 98.0% top-100 everyday coverage, 0% null inflections or missing IPA, equal `å æ ø` / `å ä ö` orthography support, structured false-friend/homograph conflict notes for English, Danish, Swedish, and Norwegian speakers, and a passing Round 4 independent blind audit (6/200 = 3.0%, Claude Opus 5.6). Entries remain `model_proposed` drafts and have not yet been validated by native listeners.

The legacy 0.4 successor preview (2,008 entries, Anki decks, Piper TTS clips) and translation bundle (418 mappings + controlled sleep/Bokmål *spise*/*brød*/calendar patterns) remain intact alongside the v2 dictionary.

Summary evaluation files live under `artifacts/v11/coverage/frequency_fresh_heldout_receipt_v0_1/`. Raw source corpora and the rest of the internal build pipeline live in `0cwa/universal-skandinavian`.
