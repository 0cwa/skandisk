# Translator notes

Skandisk and this translator are experimental, automated drafts. No comprehension measurements or native-speaker validations have been completed yet.

Sentence mode handles three small groups of patterns: sleep clauses, calendar phrases, and a narrow Norwegian Bokmål pattern using *spise* and *brød* (present/past statements, yes/no questions, and V2 time clauses, with or without `ikke`). Everything else stays untouched. This does not establish sense in context or general sentence translation.

The *spise*/*brød* pattern loosely follows examples 5 and 15 in section 2.1.1 of University of Oslo's "Tjekkisk 2012":
<https://www.hf.uio.no/ilos/tjenester/kunnskap/sprak/tsjekkisk/tsjekkisk2012/kapitler/leksjon02-1.html>.
Other tense, negation, and V2 combinations come from the project's own grammar rules, and the verb and noun senses come from Bokmålsordboka. Extraction metadata and page hashes are recorded under `controlled_clauses.predicates[].syntax_evidence`.

For restricted calendar sources, the public bundle keeps locators and hashes rather than raw source text. Bundle verification checks those hashes against the selected forms.

## Experimental browser pilot (opt-in)

The browser neural pilot is **off by default**: nothing is downloaded or run on
live typing until the user explicitly enables the opt-in checkbox on
`translation.html`. Once enabled, the rules and browser pilot use the same
text and language locally in the browser, with zero external requests or saved
input. The rules result is kept on supported sentences and the original text
outside that scope; any differing pilot output stays collapsed inside an
unverified details box.

The hosted `2026-12-01` model (`data/translation-beta-model/`) is a tiny
170,816-parameter diagnostic pilot with an incomplete vocabulary (missing some
Scandinavian letters such as `æ` and most clause verbs). It can omit or invent
words, is not a general Skandisk translator, and is currently unattributed
pending replacement with a fully documented checkpoint.

The pack includes the model, vocabulary, and shortlist. To update it, replace
those three files under [`data/translation-beta-model/`](data/translation-beta-model/)
using the same filenames, then update the version, byte lengths, and SHA-256
values in [the model manifest](data/translation-beta-model.json). Use the same
source-language tags and Bergamot format. The browser verifies byte lengths and
SHA-256 digests before starting inference.
