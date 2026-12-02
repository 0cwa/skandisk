# Translation preview

The controlled translator makes drafts for the existing sleep clauses and
calendar expressions, plus a bounded Bokmål frame using the selected
Bokmålsordboka senses for `spise` and `brød`. The eating frame supports present
and past declaratives, questions, and temporal V2 clauses, with or without
`ikke`. Other objects and clause shapes remain unsupported. This does not
establish sense in context or general sentence translation.

The object-frame syntax has a limited analogy in University of Oslo,
“Tjekkisk 2012,” section 2.1.1, examples 5 and 15:
<https://www.hf.uio.no/ilos/tjenester/kunnskap/sprak/tsjekkisk/tsjekkisk2012/kapitler/leksjon02-1.html>.
The bundle records the page hash, normalized cell hashes, and extraction method
under `controlled_clauses.predicates[].syntax_evidence`. Example 5 supplies an
affirmative past declarative with a bare bread object; example 15 supplies an
affirmative present yes/no question. Other tense and pattern combinations,
temporal V2, and optional negation are model-proposed compositions with the
project's accepted grammar and selected time/function mappings. The UiO page
does not attest Bokmål grammar or the selected Bokmålsordboka senses, which bind
the verb and object independently.

The public calendar packet retains compact locators and hashes for restricted
witnesses; raw source text is not included. Bundle verification checks the
restricted form hashes against the selected forms.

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
