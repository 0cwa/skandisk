# Translator notes

Sentence mode handles three small groups of patterns: sleep clauses, calendar phrases, and a narrow Norwegian Bokmål pattern using *spise* and *brød* (present/past statements, yes/no questions, and V2 time clauses, with or without `ikke`). Everything else stays untouched.

The *spise*/*brød* pattern loosely follows examples 5 and 15 in section 2.1.1 of University of Oslo's "Tjekkisk 2012":
<https://www.hf.uio.no/ilos/tjenester/kunnskap/sprak/tsjekkisk/tsjekkisk2012/kapitler/leksjon02-1.html>.
Other tense, negation, and V2 combinations come from the project's own grammar rules, and the verb and noun senses come from Bokmålsordboka. Extraction metadata and page hashes are recorded under `controlled_clauses.predicates[].syntax_evidence`.

For restricted calendar sources, the public bundle keeps locators and hashes rather than raw source text. Bundle verification checks those hashes against the selected forms.

## Browser model beta

The beta uses the translator's source text and language when a draft is
submitted. Selecting a local model pack enables the beta for that tab. A draft
appears as the beta result only when the model and sentence rules agree. The
separate candidate display is opt-in.

To update the compatible Bergamot model pack, edit
[the model manifest](data/translation-beta-model.json). Set its version and the
exact file name, byte length, and SHA-256 for each of the model, shortlist, and
vocabulary files. The browser verifies the selected files against that manifest
before loading them. The updated pack must use the same source-language tags
and Bergamot format. The site build includes the manifest and the browser engine.
