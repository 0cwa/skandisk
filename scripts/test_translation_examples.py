"""Exercise example discovery against the actual translation runtime."""
import subprocess
import unittest
from build_translation_site import ROOT


class ExampleDiscoveryTests(unittest.TestCase):
    def test_discovery_uses_bound_mappings_and_translator(self):
        script = r'''
const assert = require('node:assert/strict');
const fs = require('node:fs');
const api = require('./learner-site/translation.js');
const ui = fs.readFileSync('learner-site/translation-ui.js', 'utf8');
const start = ui.indexOf('  function discoverExamples(');
const end = ui.indexOf('  async function initialize()', start);
assert.ok(start >= 0 && end > start);
const discover = new Function(ui.slice(start, end) + '; return discoverExamples;')();
const bundle = JSON.parse(fs.readFileSync('learner-site/data/translation.json'));
const predicate = bundle.controlled_clauses.predicates.find(p => p.source_language === 'sv' && p.source_slot === 'present');
const mapping = bundle.mappings.find(m => m.id === predicate.mapping_ids[0]);
mapping.source_text = 'syntesover';
const translator = api.createTranslator(bundle);
const examples = discover(bundle, translator);
assert.match(examples.sv, /syntesover/);
assert.equal(translator.translate({sourceLanguage:'sv', text:examples.sv, mode:'controlled'}).sentences[0].status, 'draft');
// Exercise object-ID matching independently of the main runtime's intransitive contract.
const subject = bundle.mappings.find(m => m.source_language === 'nb' && m.role_id === 'pronoun.1pl.subject');
const verb = bundle.mappings.find(m => m.id === bundle.controlled_clauses.predicates.find(p => p.source_language === 'nb').mapping_ids[0]);
const object = {...verb, id: 'fixture-object', source_text: 'fixturebread'};
const objectBundle = structuredClone(bundle);
objectBundle.mappings.push(object);
objectBundle.controlled_clauses.patterns = ['declarative_present_bread_object'];
objectBundle.controlled_clauses.predicates = [{source_language:'nb', source_slot:'present', frame:'selected_bread_object', mapping_ids:[verb.id], object_mapping_ids:[object.id]}];
const mock = {translate: () => ({sentences:[{status:'draft', decisions:[
  {slot:'subject',selectedMappingId:subject.id}, {slot:'predicate',selectedMappingId:verb.id},
  {slot:'object',selectedMappingId:object.id}]}]})};
// Restrict the subject fixture so the mock's selection exactly matches its input.
objectBundle.mappings = objectBundle.mappings.filter(m => m.source_language !== 'nb' || !/^pronoun\..*\.subject$/.test(m.role_id || '') || m.id === subject.id);
assert.match(discover(objectBundle, mock).nb, /fixturebread/);
object.id = 'wrong-object';
assert.equal(discover(objectBundle, mock).nb, undefined);
// A large unproductive contract must remain bounded without starving later languages.
const stress = {mappings:[], controlled_clauses:{patterns:['declarative_present_intransitive'],predicates:[]}};
for (const language of ['sv','da','nb']) {
  const ids = [];
  for (let i=0; i<20; i++) {
    const id = language + '-verb-' + i;
    ids.push(id);
    stress.mappings.push({id,source_language:language,source_text:'verb'});
  }
  for (let i=0; i<30; i++) stress.mappings.push({id:language+'-subject-'+i,
    source_language:language,source_text:'subject',origin:'function_role_declaration',role_id:'pronoun.1sg.subject'});
  stress.controlled_clauses.predicates.push({source_language:language,source_slot:'present',
    frame:'intransitive_no_complement',mapping_ids:ids});
}
const calls = {sv:0,da:0,nb:0};
assert.deepEqual(discover(stress, {translate: ({sourceLanguage}) => { calls[sourceLanguage]++; return {sentences:[]}; }}), {});
assert.deepEqual(calls, {sv:100,da:100,nb:100});
delete bundle.controlled_clauses;
assert.deepEqual(discover(bundle, api.createTranslator(bundle)), {});
'''
        subprocess.run(['node', '-e', script], cwd=ROOT, check=True)


if __name__ == '__main__':
    unittest.main()
