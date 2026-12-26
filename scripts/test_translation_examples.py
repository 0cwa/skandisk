"""Exercise the Skandisk v2 translator examples against the actual v2 runtime."""
import subprocess
import unittest
from build_translation_site import ROOT


class ExampleDiscoveryTests(unittest.TestCase):
    def test_v2_examples_translate_cleanly_in_runtime(self):
        script = r'''
const assert = require('node:assert/strict');
const fs = require('node:fs');
const api = require('./learner-site/v2-translator.js');
const ui = fs.readFileSync('learner-site/translation-ui.js', 'utf8');
const match = ui.match(/let examples = (\{[\s\S]*?\n  \});/);
assert.ok(match, 'expected examples object in translation-ui.js');
const examples = new Function('return ' + match[1])();
const bundle = JSON.parse(fs.readFileSync('learner-site/data/v2-translation.json', 'utf8'));
const translator = api.createTranslator(bundle);

for (const lang of ['sv', 'da', 'nb']) {
  assert.ok(examples[lang], 'missing example for ' + lang);
  const res = translator.translate({sourceLanguage: lang, text: examples[lang], mode: 'controlled'});
  assert.equal(res.status, 'draft', `${lang} controlled example failed: ${examples[lang]}`);
  assert.equal(res.sentences.length, 1);
  assert.equal(res.sentences[0].status, 'draft');
  assert.equal(res.counts.draftSentences, 1);
  assert.equal(res.counts.abstainedSentences, 0);
}
const emptyRes = translator.translate({sourceLanguage: 'sv', text: '   ', mode: 'controlled'});
assert.equal(emptyRes.counts.draftSentences, 0);
const enRes = translator.translate({sourceLanguage: 'en', text: examples.en, mode: 'lexical'});
assert.equal(enRes.status, 'draft', `en lexical example failed: ${examples.en} -> ${enRes.text}`);

// Orthography toggle must preserve grammar and map æ/ø -> ä/ö.
const ao = translator.translate({sourceLanguage: 'nb', text: 'Jeg spiste brød i går.', mode: 'controlled', orthography: 'a_o'});
assert.equal(ao.status, 'draft');
assert.ok(ao.text.includes('bröd'), 'expected å ä ö orthography in output: ' + ao.text);

// Ungrammatical or unsupported clauses must abstain honestly.
const bad = translator.translate({sourceLanguage: 'sv', text: 'Jag sova.', mode: 'controlled'});
assert.equal(bad.status, 'unsupported');
assert.equal(bad.text, 'Jag sova.');
'''
        subprocess.run(['node', '-e', script], cwd=ROOT, check=True)


if __name__ == '__main__':
    unittest.main()
