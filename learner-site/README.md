# Translator notes

Sentence mode handles three small groups of patterns: sleep clauses, calendar phrases, and a narrow Norwegian Bokmål pattern using *spise* and *brød* (present/past statements, yes/no questions, and V2 time clauses, with or without `ikke`). Everything else stays untouched.

The *spise*/*brød* pattern loosely follows examples 5 and 15 in section 2.1.1 of University of Oslo's "Tjekkisk 2012":
<https://www.hf.uio.no/ilos/tjenester/kunnskap/sprak/tsjekkisk/tsjekkisk2012/kapitler/leksjon02-1.html>.
Other tense, negation, and V2 combinations come from the project's own grammar rules, and the verb and noun senses come from Bokmålsordboka. Extraction metadata and page hashes are recorded under `controlled_clauses.predicates[].syntax_evidence`.

For restricted calendar sources, the public bundle keeps locators and hashes rather than raw source text. Bundle verification checks those hashes against the selected forms.

## Browser model beta

The rules and browser model use the same text and language as you type. The
model downloads from the GitHub-hosted site on the first eligible input and
runs locally. The beta keeps the rules result on a supported sentence and the
original text outside that scope. A different model candidate is shown
separately as unverified. The current model translates Swedish, Danish, and
Norwegian Bokmål into Skandisk. The comparison table shows attested forms
already in the translation bundle, where available.

The model pack is a project-trained experimental checkpoint built from authored,
reviewed training pairs. The pack includes the model, vocabulary, and shortlist.
To update it, replace those three files under
[`data/translation-beta-model/`](data/translation-beta-model/) using the same
filenames, then update the version, byte lengths, and SHA-256 values in
[the model manifest](data/translation-beta-model.json). Use the same
source-language tags and Bergamot format. The browser verifies the downloaded
bytes before starting inference.
