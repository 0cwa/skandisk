Skandisk v2 — Dictionary, Anki Deck & Synthetic Audio Package
==============================================================

Contents of learner-site/downloads/v2/:
- skandisk-v2.apkg                 Anki 2.1 deck (3226 concepts, 3226 embedded Piper MP3 clips)
- skandisk-v2-dictionary.tsv       UTF-8 tab-separated wordlist (3226 concepts)
- skandisk-v2-dictionary.jsonl.gz  Full structured v2 release (inflections, IPA, sense IDs, conflicts)
- skandisk-v2-conflicts.json       Per-language false-friend & homograph index (en, da, sv, no)
- skandisk-v2-summary.json         Build metrics and passing Round 8 independent blind recheck (5/200 = 2.5%)
- skandisk-v2-audio-manifest.json  SHA-256 manifest for all 3226 Piper TTS MP3 clips (14,499,303 bytes total)

The initial Round 8 review flagged 16 of 200 rows (8%). The first recheck
found 15 of 200 (7.5%). Each recheck used the same sample after corrections and
a separate model reviewer who had not seen the previous findings.
The recheck measures residual issues in that sample only.

How to import into Anki:
1. Install Anki (https://apps.ankiweb.net/).
2. Choose File -> Import and select skandisk-v2.apkg.
3. Cards are ordered by everyday frequency rank (#1 to #3226).
   Each note uses a stable concept GUID (`skandisk-v2-<concept_id>`) so future v2.x updates
   can refresh card content without losing your review history.
4. The deck keeps its original name, Skandisk v2 (3,225 concepts), so updates add cards
   to the same deck. This package contains 3,226 notes.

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
