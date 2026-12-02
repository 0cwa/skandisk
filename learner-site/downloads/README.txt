Skandisk v0.1 preview — 1,833 Anki cards (1,853 wordlist entries)

Import the .apkg file into Anki. New cards follow the wordlist order; to study in that order, set Anki's new-card order to insertion order and turn off random ordering.

Note GUIDs stay stable across updates, so reordering cards won't reset your review history. Only recognition cards are enabled by default (production cards are opt-in; listening and sentence templates are off in this text-only build).

Package revision: 1. When releasing wording or template updates, bump --revision so Anki's "If newer" import picks them up.

TSV import: import the .apkg first to install the note type, then import the .tsv with HTML enabled and the GUID column mapped.

Sources: releases/v1.0 curriculum.csv and lexicon.csv, plus English sidecar 0.2. See manifest.json and SOURCE_ATTRIBUTION.md for details.
