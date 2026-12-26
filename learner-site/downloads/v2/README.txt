Skandisk v2 — Dictionary, Anki Deck & Synthetic Audio Package
==============================================================

Contents of learner-site/downloads/v2/:
- skandisk-v2.apkg                 Anki 2.1 deck (3225 concepts, 3225 embedded Piper MP3 clips)
- skandisk-v2-dictionary.tsv       UTF-8 tab-separated wordlist (3225 concepts)
- skandisk-v2-dictionary.jsonl.gz  Full structured v2 release (inflections, IPA, sense IDs, conflicts)
- skandisk-v2-conflicts.json       Per-language false-friend & homograph index (en, da, sv, no)
- skandisk-v2-summary.json         Build metrics and passing Round 4 independent blind audit (6/200 = 3.0%)
- skandisk-v2-audio-manifest.json  SHA-256 manifest for all 3225 Piper TTS MP3 clips (14,502,962 bytes total)

How to import into Anki:
1. Install Anki (https://apps.ankiweb.net/).
2. Choose File -> Import and select skandisk-v2.apkg.
3. Cards are ordered by everyday frequency rank (#1 to #3225).
   Each note uses a stable concept GUID (`skandisk-v2-<concept_id>`) so future v2.x updates
   can refresh card content without losing your review history.

What each Anki card includes:
- Primary Skandisk form (å æ ø), automatic å ä ö equivalent when different, and accepted alternatives
- Synthetic citation-word audio rendered from the exact v2 IPA (no spelling-to-sound guessing)
- Norwegian-anchored clear IPA plus accepted Swedish/Danish/Norwegian speaker variants
- Full inflection paradigm (0 empty cells)
- Swedish (SALDO), Danish (DanNet/COR), and Norwegian Bokmål (UiB) equivalents and sense IDs
- False-friend and homograph warnings tailored to English, Danish, Swedish, and Norwegian speakers

Important caveats:
- Meanings, forms, inflections, and IPA are `model_proposed` drafts backed by source dictionaries
  and automated rules; they have not yet been validated by native listeners.
- Audio clips are synthetic Piper 1.8.0 TTS renderings (`no_NO-talesyntese-medium`, revision
  `6b9cfaacb4fb2e02a9621227e3c1a48bec9710c3`) driven directly from v2's IPA symbols. They are synthetic study drafts,
  not native recordings or phonetic verification.
