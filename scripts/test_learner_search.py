#!/usr/bin/env python3
"""Execute the actual browser search helper, including anti-compound cases."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SearchTests(unittest.TestCase):
    def test_javascript_ranking_and_nonmutation(self):
        self.assertIsNotNone(shutil.which('node'), 'Node.js is required; CI provisions Node 22.')
        source = r'''
const assert = require('node:assert/strict');
const api = require('./learner-site/search.js');
const rows = [
  {candidate_id:'moon',form:'nymåne',english_gloss:'new moon',pos:'NOUN'},
  {candidate_id:'renew',form:'fornye',english_gloss:'renew',pos:'VERB'},
  {candidate_id:'fresh',form:'frisk',english_gloss:'fresh',english_definition:'something new'},
  {candidate_id:'new',form:'ny',english_gloss:'new',pos:'ADJ'},
  {candidate_id:'new-b',form:'ny',english_gloss:'new',pos:'ADJ'},
];
const before = JSON.stringify(rows);
assert.equal(api.search(rows,'ny')[0].candidate_id,'new');
assert.equal(api.search(rows,'new')[0].candidate_id,'new');
assert.equal(api.search(rows,'new-b')[0].candidate_id,'new-b');
assert.deepEqual(api.search(rows,'ny').slice(0,2).map(r=>r.candidate_id),['new','new-b']);
assert.equal(api.hasDirectMatch(rows.slice(0,3),'new'),false);
assert.equal(api.hasDirectMatch(rows.slice(0,3),'ny'),false);
assert.equal(api.hasDirectMatch(rows,'NEW'),true);
assert.deepEqual(api.search(rows,'  '),rows);
assert.deepEqual(api.search(rows,'absent'),[]);
assert.equal(JSON.stringify(rows),before);
assert.equal(api.rank({form:'A\u030a'},'å'),1);
assert.equal(api.hasDirectMatch([{form:'x',english_gloss:'new moon; renew'}],'new'),false);
// Identity/substring/form matches never change POS or evidence metadata.
assert.equal(api.search([{form:'ny',pos:'NOUN',country_support:'unknown'}],'ny')[0].pos,'NOUN');
assert.equal(api.search(rows,'new').length,5);
console.log('14 search assertions passed');
'''
        result = subprocess.run(['node', '-e', source], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('14 search assertions passed', result.stdout)

    def test_only_explicit_form_aliases_are_searchable(self):
        source = r'''
const assert = require('node:assert/strict');
const api = require('./learner-site/search.js');
const car = {candidate_id:'usc4_car',form:'bil',english_gloss:'car',
  english_definition:'A four-wheeled motor vehicle.',
  form_aliases:[
    {form:'automobil',label:'previous learner form',searchable:true},
    {form:'motorcar',label:'unselected native alternative',searchable:false},
  ],
  selected_source_basis:{native_forms_by_country:{sv:'automobil',da:'automobil',no:'bil'}}};
const rows = [car,{candidate_id:'other',form:'motorcar',english_gloss:'motor vehicle'}];
assert.equal(api.search(rows,'automobil')[0].candidate_id,'usc4_car');
assert.equal(api.hasDirectMatch(rows,'automobil'),true);
assert.equal(api.search(rows,'auto')[0].candidate_id,'usc4_car');
assert.equal(api.search(rows,'motorcar')[0].candidate_id,'other');
assert.equal(api.search([car],'source alternative').length,0);
assert.equal(api.search([car],'automobil').length,1);
console.log('explicit form alias assertions passed');
'''
        result = subprocess.run(['node', '-e', source], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('explicit form alias assertions passed', result.stdout)

    def test_script_order(self):
        html = (ROOT / 'learner-site/index.html').read_text()
        self.assertLess(html.index('./search.js'), html.index('./app.js'))

    def test_additive_preview_allowlist_can_retain_multiple_preview_origins(self):
        source = r'''
const assert = require('node:assert/strict');
const catalog = require('./learner-site/preview-catalog.js');
const curriculum = {preview_id:'base',preview_metadata:{preview_id:'expanded',
  accepted_candidate_ids:['expanded-ok'],updated_compatible_candidate_ids:[],
  retained_candidate_ids:[],additional_previews:[{preview_id:'frequency-r5',accepted_candidate_ids:['r5-ok']} ]}};
const rows = [
  {candidate_id:'baseline',inventory_origin:'learner-0.2'},
  {candidate_id:'expanded-ok',inventory_origin:'expanded'},
  {candidate_id:'expanded-no',inventory_origin:'expanded'},
  {candidate_id:'r5-ok',inventory_origin:'frequency-r5'},
  {candidate_id:'r5-no',inventory_origin:'frequency-r5'},
  {candidate_id:'unrelated-successor',inventory_origin:'successor-hidden'},
];
assert.deepEqual(catalog.visibleEntries({...curriculum,entries:rows}).map(x=>x.candidate_id),
  ['baseline','expanded-ok','r5-ok']);
assert.equal(catalog.isPreviewRecord(curriculum, rows[3]), true);
assert.equal(catalog.isPreviewRecord(curriculum, rows[4]), false);
console.log('multi-preview allowlist assertions passed');
'''
        result = subprocess.run(['node', '-e', source], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('multi-preview allowlist assertions passed', result.stdout)


if __name__ == '__main__':
    unittest.main()
