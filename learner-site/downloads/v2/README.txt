Skandisk v2 — Dictionary, Anki Deck & Synthetic Audio Package
==============================================================

Contents of learner-site/downloads/v2/:
- skandisk-v2.apkg                 Anki 2.1 deck (3201 concepts, 3201 embedded Piper MP3 clips)
- skandisk-v2-dictionary.tsv       UTF-8 tab-separated wordlist (3201 concepts) (covering 3,226 source concept IDs via 25 merged aliases)
- skandisk-v2-dictionary.jsonl.gz  Full structured v2 release (inflections, IPA, sense IDs, conflicts)
- skandisk-v2-conflicts.json       Per-language false-friend & homograph index (en, da, sv, no)
- skandisk-v2-summary.json         Build metrics and passing Round 12 independent blind recheck (9/200 = 4.5%)
- skandisk-v2-audio-manifest.json  SHA-256 manifest for all 3201 Piper TTS MP3 clips (14,383,315 bytes total)

The initial Round 12 review flagged 22 of 200 rows (11.0%). The 1st recheck found 13 of 200 rows (6.5%). The 2nd recheck found 4 of 200 rows (2.0%). The final Round 12 independent blind recheck (GPT-6.3 Astra (independent same-sample recheck, Round 12)) found 9 of 200 rows (4.5%) against a 5% limit. Errors by criterion: sense: 9, form: 0, register: 0, morphology: 0, ipa: 0. 12 borderline observations were logged separately without counting as errors. Same-sample sequence: 22/200 = 11.0% -> 13/200 = 6.5% -> 4/200 = 2.0% -> 9/200 = 4.5%. All checks in this sequence used the same sample after corrections (each recheck by a separate model reviewer who had not seen the previous findings) and measure residual issues in that sample only, not fresh validation.

How to import into Anki:
1. Install Anki (https://apps.ankiweb.net/).
2. Choose File -> Import and select skandisk-v2.apkg.
3. Cards are ordered by everyday frequency rank (#1 to #3201).
   Each note uses a stable concept GUID (`skandisk-v2-<concept_id>`) so future v2.x updates
   can refresh card content without losing your review history.
4. The deck keeps its original name, Skandisk v2 (3,225 concepts), so updates add cards
   to the same deck. This package contains 3,201 notes (covering 3,226 source concept IDs via 25 merged aliases).

Upgrading from an earlier v2 deck (optional alias note suspension):
- Before upgrading, back up your Anki collection or export any personal edits that predate
  this deck revision so nothing you customized earlier is overwritten unexpectedly.
- Importing skandisk-v2.apkg with Anki's default "Update notes: if newer" setting updates
  canonical notes whose deck revision is newer while keeping your review history and preserving
  any private edits you made more recently in your collection.
- The 25 retired duplicate alias notes remain in your collection so no learner
  history is deleted.
- To find and optionally suspend (rather than delete) unsuspended retired alias notes in Anki:
  1. Open Browse in Anki.
  2. Paste the search query below into the search box and press Enter (the -is:suspended filter
     excludes already-suspended notes so repeating this step cannot unsuspend them):
     -is:suspended (ConceptId:c_034b40e394 OR ConceptId:c_125a7a241f OR ConceptId:c_1d46e3313b OR ConceptId:c_1ead41a0c9 OR ConceptId:c_2398dd7c5a OR ConceptId:c_2a5e4e36b7 OR ConceptId:c_2c805b4783 OR ConceptId:c_30d236d984 OR ConceptId:c_30e173ff03 OR ConceptId:c_3abdda3b15 OR ConceptId:c_473c7b2eff OR ConceptId:c_5157f74cfd OR ConceptId:c_580e07d0ba OR ConceptId:c_62dd465c7c OR ConceptId:c_71b20ed520 OR ConceptId:c_7abb9f63cc OR ConceptId:c_8ea82db561 OR ConceptId:c_9602b0e84b OR ConceptId:c_97c6d70f83 OR ConceptId:c_a550c3aa0a OR ConceptId:c_ca62ad759c OR ConceptId:c_d0a83c49ac OR ConceptId:c_d56f9ad94d OR ConceptId:c_e8aa7c9edc OR ConceptId:c_f9945ea986)
  3. Select all matching notes and press Ctrl+J (Toggle Suspend).
- Retired alias -> canonical concept map:
  c_034b40e394 -> c_e542cadb16 (imellem)
  c_125a7a241f -> c_42d75ab7ef (atter)
  c_1d46e3313b -> c_42f5cc58c4 (holdning)
  c_1ead41a0c9 -> c_4bd662d8a5 (eftersom)
  c_2398dd7c5a -> c_b8b5935e22 (skrive under)
  c_2a5e4e36b7 -> c_dd04a96562 (reducere)
  c_2c805b4783 -> c_d47b74dc9a (publicere)
  c_30d236d984 -> c_1b90c44c5e (effekt)
  c_30e173ff03 -> c_91d6232ade (søke)
  c_3abdda3b15 -> c_b0ba645eec (innflytelse)
  c_473c7b2eff -> c_1f89dd88c5 (hele)
  c_5157f74cfd -> c_9aa7005e23 (befri)
  c_580e07d0ba -> c_bc3e561111 (avfall)
  c_62dd465c7c -> c_4dd4a8d689 (informere)
  c_71b20ed520 -> c_a36b58a02a (skinne)
  c_7abb9f63cc -> c_26bbded431 (vestlig)
  c_8ea82db561 -> c_45c4fa631c (stifte)
  c_9602b0e84b -> c_9ad994a896 (bak)
  c_97c6d70f83 -> c_bfcac361d9 (naturligvis)
  c_a550c3aa0a -> c_8893a01341 (dykke)
  c_ca62ad759c -> c_02db5e57b0 (ting)
  c_d0a83c49ac -> c_7bf7f17955 (oplysning)
  c_d56f9ad94d -> c_175ae376ca (omtale)
  c_e8aa7c9edc -> c_1e89d8632d (virke)
  c_f9945ea986 -> c_705eb0dce4 (trene)

What each Anki card includes:
- Primary Skandisk form (å æ ø), automatic å ä ö equivalent when different, and accepted alternatives
- Synthetic citation-word audio rendered from the exact v2 IPA (no spelling-to-sound guessing)
- Norwegian-anchored clear IPA plus accepted Swedish/Danish/Norwegian speaker variants
- Class-appropriate inflection paradigm (0 empty cells; singular-only nouns and non-gradable adjectives omit inapplicable slots)
- Swedish (SALDO), Danish (DanNet/COR), and Norwegian Bokmål (UiB) equivalents and sense IDs
- False-friend and homograph warnings tailored to English, Danish, Swedish, and Norwegian speakers

Important caveats:
- Meanings, forms, inflections, and IPA are `model_proposed` drafts backed by source dictionaries
  and automated rules; they have not yet been validated by native listeners.
- Audio clips are synthetic Piper 1.8.0 TTS renderings (`no_NO-talesyntese-medium`, revision
  `6b9cfaacb4fb2e02a9621227e3c1a48bec9710c3`) driven directly from v2's IPA symbols. They are synthetic study drafts,
  not native recordings or phonetic verification.
