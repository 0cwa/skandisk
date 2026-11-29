#!/usr/bin/env python3
"""Exercise the real browser translation engine with disclosed model DEV fixtures.

These behavior tests do not measure translation quality or native comprehension.
"""
import shutil
import subprocess
import unittest

from build_translation_site import ROOT

PRELUDE = r'''
const assert = require('node:assert/strict');
const api = require('./learner-site/translation.js');
const hash = 'a'.repeat(64);
const input = {path:'implementation/dev_fixture.json',sha256:hash};
function row(id, language, source, target, extra={}) {
  return {id,source_language:language,source_text:source,target_text:target,
    candidate_id:id,intent_id:null,pos:'NOUN',source_slot:'citation',target_slot:'citation',
    evidence_class:'model_proposed',kind:'lexical_candidate',meaning:'Declared DEV test meaning.',
    source_refs:[{source_sha256:hash}],input_ref:input,...extra};
}
function bundle(rows) {
  return {schema:api.SCHEMA,target_id:'project',version:'0.1',
    input_hashes:{[input.path]:hash},mappings:rows};
}
function run(rows, text, sourceLanguage='sv') {
  return api.translate({sourceLanguage,text},bundle(rows));
}
function conserved(result) {
  assert.equal(result.segments.map(x=>x.sourceText).join(''),result.sourceText);
  assert.equal(result.segments.map(x=>x.targetText).join(''),result.text);
  let previous = 0;
  for (const segment of result.segments) {
    assert.equal(segment.sourceStart,previous);
    assert.equal(result.sourceText.slice(segment.sourceStart,segment.sourceEnd),segment.sourceText);
    previous = segment.sourceEnd;
  }
  assert.equal(previous,result.sourceText.length);
  assert.equal(result.completeTranslation,false);
}
function clauseBundle() {
  // These are model-authored DEV fixtures for the runtime contract, not a
  // corpus or a new linguistic decision. The real bundle is checked separately.
  const rows = [];
  const predicates = [];
  function roleRow(id,language,source,target,role) {
    return row(id,language,source,target,{pos:'FUNCTION',source_slot:role,target_slot:role,
      origin:'function_role_declaration',source_kind:'project_declaration',role_id:role});
  }
  for (const language of ['sv','da','nb']) {
    rows.push(roleRow(language+'-subject',language,language==='sv'?'jag':'jeg','jeg','pronoun.1sg.subject'));
    rows.push(roleRow(language+'-negation',language,language==='sv'?'inte':'ikke','ikke','negation'));
    rows.push(row(language+'-present',language,'sover','sover',{pos:'VERB',candidate_id:'fixture-sleep',
      intent_id:'fixture-sleep-intent',source_slot:'present',target_slot:'present'}));
    const temporal = [];
    if (language!=='sv') {
      for (const [name,source] of [['today','i dag'],['yesterday','i går'],['tomorrow','i morgen']]) {
        rows.push(row(language+'-'+name,language,source,source,{pos:'FUNCTION',kind:'phrase',
          source_slot:'invariant_expression',target_slot:'invariant_expression'}));
      }
      temporal.push(language+'-today');
    }
    predicates.push({candidate_id:'fixture-sleep',intent_id:'fixture-sleep-intent',source_language:language,
      source_slot:'present',target_slot:'present',frame:'intransitive_no_complement',
      origin:'existing_selected_intent_scope',scope_input_ref:input,scope_record_sha256:hash,
      frame_evidence_class:'model_proposed',input_refs:[input],mapping_ids:[language+'-present'],
      temporal_mapping_ids:temporal});
  }
  rows.push(roleRow('nb-you-subject','nb','dere','ni','pronoun.2pl.subject'));
  rows.push(roleRow('nb-you-object','nb','dere','jer','pronoun.2pl.object'));
  rows.push(roleRow('nb-he-subject','nb','han','han','pronoun.3sg_masc.subject'));
  rows.push(roleRow('nb-he-object','nb','han','ham','pronoun.3sg_masc.object'));
  rows.push(roleRow('nb-him-object','nb','ham','ham','pronoun.3sg_masc.object'));
  rows.push(row('sv-infinitive','sv','sova','sove',{pos:'VERB',source_slot:'infinitive',target_slot:'infinitive'}));
  rows.push(row('nb-past','nb','sov','sov',{pos:'VERB',candidate_id:'fixture-sleep',intent_id:'fixture-sleep-intent',
    source_slot:'past',target_slot:'past'}));
  rows.push(row('nb-other-verb','nb','gjør','gør',{pos:'VERB',source_slot:'present',target_slot:'present'}));
  predicates.push({...predicates.find(p=>p.source_language==='nb'),source_slot:'past',target_slot:'past',
    mapping_ids:['nb-past'],temporal_mapping_ids:['nb-today','nb-yesterday']});
  return {...bundle(rows),controlled_clauses:{schema:api.CLAUSE_SCHEMA,evidence_class:'model_proposed',
    grammar_input_refs:[input],patterns:[...api.CLAUSE_RULES],predicates}};
}
function controlled(text,sourceLanguage='sv',data=clauseBundle()) {
  const result = api.translate({text,sourceLanguage,mode:'controlled'},data);
  conserved(result);
  assert.equal(result.mode,'controlled_draft');
  assert.equal(result.evidenceClass,'model_proposed');
  let end = 0;
  for (const sentence of result.sentences) {
    assert(sentence.sourceStart>=end);
    assert.equal(result.sourceText.slice(sentence.sourceStart,sentence.sourceEnd),sentence.sourceText);
    if (sentence.status==='abstained') {
      assert.equal(sentence.targetText,sentence.sourceText);
      assert.equal(sentence.decisions.length,0);
      assert(sentence.reasonCodes.length>0);
    }
    end=sentence.sourceEnd;
  }
  return result;
}
'''


class TranslationRuntimeTests(unittest.TestCase):
    def node(self, code):
        self.assertIsNotNone(shutil.which('node'), 'Node.js is required; CI provisions Node 22.')
        result = subprocess.run(['node', '-e', PRELUDE + code], cwd=ROOT,
                                text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_committed_bundle_is_usable_without_silent_mapping_loss(self):
        self.node(r'''
const fs = require('node:fs');
const data = JSON.parse(fs.readFileSync('./learner-site/data/translation.json','utf8'));
const engine = api.createTranslator(data);
for (const mapping of data.mappings) {
  const result = engine.translate({sourceLanguage:mapping.source_language,text:mapping.source_text});
  assert(result.segments.some(segment=>segment.candidates.some(choice=>choice.id===mapping.id)),mapping.id);
  conserved(result);
}
for (const [sourceLanguage,text,target,status] of [
  ['sv','Jag sover inte.','Jeg sover ikke.','draft'],
  ['da','Jeg sover ikke.','Jeg sover ikke.','draft'],
  ['nb','Jeg sover ikke.','Jeg sover ikke.','draft'],
  ['da','i','i','unsupported'],['sv','er','er','unsupported'],['sv','de','de','unsupported'],
  ['nb','han','han','ambiguous'],['nb','dere','dere','ambiguous'],
  ['sv','ni','ni','draft'],['da','ni','nio','draft'],['nb','ni','nio','draft'],['sv','nio','nio','draft'],
]) {
  const result = engine.translate({sourceLanguage,text});
  assert.equal(result.text,target);
  assert.equal(result.status,status);
  conserved(result);
}
for (const mapping of data.mappings.filter(row=>row.origin==='function_role_declaration')) {
  assert.equal(mapping.evidence_class,'model_proposed');
  assert.equal(mapping.intent_id,null);
  assert(mapping.source_refs.every(ref=>ref.evidence_class==='model_proposed'&&ref.source_sense_id===null));
}
''')

    def test_language_specific_drafts_and_original_offsets(self):
        self.node(r'''
const rows = [row('sv-water','sv','vatten','vann'),row('da-water','da','vand','vann'),
  row('nb-hello','nb','hei','hej'),row('sv-eye','sv','öga','øye'),row('sv-year','sv','år','år')];
for (const [language,text,expected] of [['sv','Vatten!','Vann!'],['da','VAND!','VANN!'],['nb','Hei.','Hej.']]) {
  const result = run(rows,text,language);
  assert.equal(result.text,expected);
  assert.equal(result.status,'draft');
  assert.equal(result.segments[0].candidates[0].source_language,language);
  conserved(result);
}
const decomposed = run(rows,'💧 O\u0308ga, a\u030ar. ar');
assert.equal(decomposed.text,'💧 Øye, år. ar');
assert.equal(decomposed.status,'partial');
assert.equal(decomposed.segments.find(x=>x.status==='mapped').sourceStart,3);
assert.equal(decomposed.segments.find(x=>x.status==='mapped').sourceEnd,7);
assert.equal(decomposed.unresolvedSpans[0].sourceText,'ar');
conserved(decomposed);
assert.equal(run(rows,'vand','sv').status,'unsupported');
assert.equal(run(rows,'  \n\t').status,'empty');
''')

    def test_longest_phrase_and_boundaries_without_whitespace_loss(self):
        self.node(r'''
const rows = [row('thanks','sv','tack','takk'),row('thanks-a-lot','sv','tack så mycket','tusen takk',{kind:'phrase'}),
  row('water','sv','vatten','vann')];
const phrase = run(rows,'Tack så mycket!\nvatten\t okänt');
assert.equal(phrase.text,'Tusen takk!\nvann\t okänt');
assert.equal(phrase.segments[0].candidates[0].id,'thanks-a-lot');
conserved(phrase);
for (const input of ['tack\nså mycket','tack, så mycket','tack  så mycket','tack\tså mycket']) {
  const output = run(rows,input);
  assert.equal(output.segments[0].candidates[0].id,'thanks');
  assert.equal(output.text,'takk'+input.slice(4));
  conserved(output);
}
for (const input of ['vattenflaska','vatten-flaska','vatten\u2011flaska','vatten_2','2vatten',"vatten's"]) {
  const output = run(rows,input);
  assert.equal(output.text,input);
  assert.equal(output.counts.mapped,0);
  conserved(output);
}
''')

    def test_all_sense_alternatives_remain_ambiguous_even_same_target(self):
        self.node(r'''
const rows = [row('a','sv','gift','gift',{meaning:'married'}),row('b','sv','gift','gift',{meaning:'poison'}),
  row('hello','sv','hej','hej'),row('phrase-a','sv','tack så','takk',{kind:'phrase'}),
  row('phrase-b','sv','tack så','takk',{kind:'phrase',meaning:'Other stipulated DEV analysis.'}),
  row('short','sv','tack','takk')];
const ambiguous = run(rows,'Gift hej okänt');
assert.equal(ambiguous.status,'ambiguous');
assert.equal(ambiguous.text,'Gift hej okänt');
assert.deepEqual(ambiguous.segments[0].candidates.map(x=>x.meaning),['married','poison']);
assert.equal(ambiguous.unresolvedSpans.length,2);
conserved(ambiguous);
const phrase = run(rows,'tack så');
assert.equal(phrase.status,'ambiguous');
assert.deepEqual(phrase.segments[0].candidates.map(x=>x.id),['phrase-a','phrase-b']);
assert.equal(phrase.text,'tack så');
conserved(phrase);
''')

    def test_numbers_links_email_and_code_are_preserved(self):
        self.node(r'''
const rows = [row('water','sv','vatten','vann'),row('hello','sv','hej','hej')];
const text = 'vatten 12,50 2026-11-12 +46 10% https://example.test/vatten?hej=1 '
  + 'www.example.test/vatten user.vatten+hej@example.test åse@vatten.se vatten.se/vatten `vatten` ```\nvatten\n``` '
  + '~~~\nvatten\n~~~\nvatten';
const result = run(rows,text);
assert.equal(result.text,'vann'+text.slice(6,-6)+'vann');
assert.equal(result.counts.mapped,2);
for (const reason of ['number','url','email','code']) {
  assert(result.segments.some(x=>x.status==='preserved'&&x.reason===reason));
}
conserved(result);
assert.equal(run(rows,'`vatten').text,'`vatten');
assert.equal(run(rows,'```\nvatten').text,'```\nvatten');
assert.equal(run(rows,'``vatten``').text,'``vatten``');
''')

    def test_morphological_slots_do_not_collapse(self):
        self.node(r'''
const rows = [row('sleep-inf','sv','sova','sove',{pos:'VERB',source_slot:'infinitive',target_slot:'infinitive'}),
  row('sleep-present','sv','sover','sover',{pos:'VERB',source_slot:'present',target_slot:'present'})];
assert.equal(run(rows,'sova').text,'sove');
assert.equal(run(rows,'sov').status,'unsupported');
const present = run(rows,'sover');
assert.equal(present.segments[0].candidates[0].source_slot,'present');
assert.throws(()=>api.createTranslator(bundle([row('bad','sv','kunna','kan',
  {source_slot:'infinitive',target_slot:'present'})])),e=>e.code==='invalid_bundle');
assert.throws(()=>api.createTranslator(bundle([row('bad','sv','kunna','kan',
  {source_slot:null,target_slot:'present'})])),e=>e.code==='invalid_bundle');
''')

    def test_input_and_bundle_fail_closed(self):
        self.node(r'''
const good = bundle([row('hello','sv','hej','hej')]);
const engine = api.createTranslator(good);
for (const sourceLanguage of ['nn','no','en','project','SV',null,undefined]) {
  assert.throws(()=>engine.translate({sourceLanguage,text:'hej'}),e=>e.code==='unsupported_language');
}
for (const request of [null,{}, {sourceLanguage:'sv',text:42}]) {
  assert.throws(()=>engine.translate(request),e=>e.code==='invalid_request');
}
assert.throws(()=>engine.translate({sourceLanguage:'sv',text:'x'.repeat(api.MAX_TEXT_LENGTH+1)}),
  e=>e.code==='input_too_long');
assert.equal(engine.translate({sourceLanguage:'sv',text:'x'.repeat(api.MAX_TEXT_LENGTH)}).status,'unsupported');
for (const change of [{schema:'new'},{version:'99'},{target_id:'sv'},{input_hashes:{}},
  {mappings:[row('same','sv','hej','hej'),row('same','da','hej','hej')]},
  {mappings:[row('bad','nn','hei','hej')]},
  {mappings:[row('bad','sv','hej','hej',{input_ref:{path:input.path,sha256:'b'.repeat(64)}})]},
  {mappings:[row('bad','sv','hej\nhej','hej')]},
  {mappings:[row('bad','sv','hej','hej',{evidence_class:'source_attested'})]}]) {
  assert.throws(()=>api.validateBundle({...good,...change}),e=>e.code==='invalid_bundle');
}
const cyclic = {...good}; cyclic.self = cyclic;
assert.throws(()=>api.validateBundle(cyclic),e=>e.code==='invalid_bundle');
''')

    def test_engine_snapshot_is_stable_and_text_is_never_executed(self):
        self.node(r'''
const data = bundle([row('water','sv','vatten','vann')]);
const engine = api.createTranslator(data);
data.mappings[0].target_text = 'CHANGED';
data.input_hashes[input.path] = 'b'.repeat(64);
const first = engine.translate({sourceLanguage:'sv',text:'vatten'});
assert.equal(first.text,'vann');
assert.equal(first.inputHashes[input.path],hash);
assert(Object.isFrozen(first.segments[0].candidates[0]));
assert.deepEqual(first,engine.translate({sourceLanguage:'sv',text:'vatten'}));
globalThis.translationAttack = false;
const hostile = '<img src=x onerror="globalThis.translationAttack=true"> '
  + '<script>globalThis.translationAttack=true</script>';
const result = engine.translate({sourceLanguage:'sv',text:hostile});
assert.equal(result.text,hostile);
assert.equal(globalThis.translationAttack,false);
conserved(result);
''')

    def test_controlled_mode_is_explicit_and_never_silently_uses_lexical_output(self):
        self.node(r'''
const data = clauseBundle();
const engine = api.createTranslator(data);
const request = {sourceLanguage:'sv',text:'Jag sover okänt.'};
assert.deepEqual(engine.translate(request),engine.translate({...request,mode:'lexical'}));
const result = controlled(request.text,'sv',data);
assert.equal(result.text,request.text);
assert.equal(result.status,'unsupported');
assert.equal(result.lexicalSuggestions.text,'Jeg sover okänt.');
assert.equal(result.sentences[0].reasonCodes[0],'unknown_source_word');
delete data.controlled_clauses;
const unavailable = controlled('Jag sover.','sv',data);
assert.equal(unavailable.text,'Jag sover.');
assert.equal(unavailable.sentences[0].reasonCodes[0],'grammar_contract_unavailable');
for (const mode of [null,'','controlled_draft','automatic',true,42]) {
  assert.throws(()=>engine.translate({...request,mode}),error=>error.code==='invalid_request');
}
assert.throws(()=>engine.translate({sourceLanguage:'nn',text:'Eg søv.',mode:'controlled'}),
  error=>error.code==='unsupported_language');
assert.throws(()=>engine.translate({...request,text:'x'.repeat(api.MAX_TEXT_LENGTH+1),mode:'controlled'}),
  error=>error.code==='input_too_long');
assert.equal(controlled(' \t\n\r\n').status,'empty');
''')

    def test_controlled_present_past_negation_question_and_temporal_frames(self):
        self.node(r'''
const data = clauseBundle();
for (const [language,text,target,rule] of [
  ['sv','Jag sover.','Jeg sover.','declarative_present_intransitive'],
  ['sv','Jag sover inte.','Jeg sover ikke.','declarative_present_intransitive'],
  ['sv','Sover jag inte?','Sover jeg ikke?','question_present_intransitive'],
  ['sv','JAG SOVER INTE!','JEG SOVER IKKE!','declarative_present_intransitive'],
  ['da','Jeg sover ikke.','Jeg sover ikke.','declarative_present_intransitive'],
  ['da','Sover jeg?','Sover jeg?','question_present_intransitive'],
  ['da','I dag sover jeg ikke.','I dag sover jeg ikke.','temporal_v2_present_intransitive'],
  ['nb','Jeg sover','Jeg sover','declarative_present_intransitive'],
  ['nb','Sover jeg ikke?','Sover jeg ikke?','question_present_intransitive'],
  ['nb','I dag sover jeg.','I dag sover jeg.','temporal_v2_present_intransitive'],
  ['nb','Jeg sov ikke.','Jeg sov ikke.','declarative_past_intransitive'],
  ['nb','Sov jeg ikke?','Sov jeg ikke?','question_past_intransitive'],
  ['nb','I går sov jeg ikke.','I går sov jeg ikke.','temporal_v2_past_intransitive'],
  ['nb','I dag sov jeg.','I dag sov jeg.','temporal_v2_past_intransitive'],
]) {
  const result=controlled(text,language,data);
  assert.equal(result.text,target,text);
  assert.equal(result.status,'draft',text);
  const sentence=result.sentences[0];
  assert.deepEqual(sentence.ruleIds,[rule]);
  assert.deepEqual(sentence.grammarInputRefs,[input]);
  assert.deepEqual(sentence.predicateInputRefs,[input]);
  assert.deepEqual(sentence.predicateScopeInputRef,input);
  assert.equal(sentence.predicateScopeRecordSha256,hash);
  assert.equal(sentence.frame,'intransitive_no_complement');
  assert.equal(sentence.tense,rule.includes('_past_')?'past':'present');
  for (const decision of sentence.decisions) {
    assert.equal(text.slice(decision.sourceStart,decision.sourceEnd),decision.sourceText);
    assert.equal(decision.evidenceClass,'model_proposed');
    assert.equal(decision.sourceSlot,decision.targetSlot);
    assert(decision.candidates.some(candidate=>candidate.id===decision.selectedMappingId));
  }
}
''')

    def test_controlled_roles_require_a_complete_unique_frame_and_retain_alternatives(self):
        self.node(r'''
const data=clauseBundle();
for (const [text,target,selected] of [['Dere sover ikke.','Ni sover ikke.','nb-you-subject'],
  ['Han sov.','Han sov.','nb-he-subject']]) {
  const result=controlled(text,'nb',data);
  assert.equal(result.status,'draft');
  assert.equal(result.text,target);
  const subject=result.sentences[0].decisions.find(decision=>decision.slot==='subject');
  assert.equal(subject.selectedMappingId,selected);
  assert.equal(subject.candidates.length,2);
  assert.equal(subject.alternativeMappingIds.length,1);
  assert.equal(result.lexicalSuggestions.status,'ambiguous');
}
for (const text of ['dere','han','Ham sover.','Dere gjør.','Dere sover jeg.']) {
  const result=controlled(text,'nb',data);
  assert.equal(result.status,'unsupported',text);
  assert.equal(result.text,text);
}
assert.equal(api.translate({sourceLanguage:'nb',text:'dere'},data).status,'ambiguous');
for (const change of ['second-subject','same-target-sense','other-role']) {
  const variant=clauseBundle();
  const subject=variant.mappings.find(row=>row.id==='nb-you-subject');
  const addition={...subject,id:'duplicate-reading',candidate_id:'distinct-retained-reading'};
  if (change==='other-role') Object.assign(addition,{role_id:'possessive.2pl',source_slot:'possessive.2pl',target_slot:'possessive.2pl'});
  if (change==='second-subject') addition.target_text='other';
  variant.mappings.push(addition);
  const result=controlled('Dere sover.','nb',variant);
  assert.equal(result.status,'unsupported');
  assert.equal(result.text,'Dere sover.');
  assert.deepEqual(result.sentences[0].reasonCodes,['ambiguous_clause_analysis']);
}
for (const id of ['nb-present','nb-negation','nb-today']) {
  const variant=clauseBundle();
  variant.mappings.push({...variant.mappings.find(row=>row.id===id),id:'retained-other-sense'});
  const result=controlled('I dag sover jeg ikke.','nb',variant);
  assert.equal(result.text,'I dag sover jeg ikke.');
  assert.equal(result.status,'unsupported');
  assert.deepEqual(result.sentences[0].reasonCodes,['ambiguous_clause_analysis']);
}
''')

    def test_controlled_predicate_and_temporal_eligibility_do_not_follow_lexical_coverage(self):
        self.node(r'''
const data=clauseBundle();
for (const [language,text] of [
  ['sv','Jag sova.'],['sv','Jag sov.'],['da','Jeg sov.'],['nb','Jeg gjør.'],
  ['da','I går sover jeg.'],['nb','I går sover jeg.'],['nb','I morgen sover jeg.'],
  ['nb','I morgen sov jeg.'],['sv','I dag sover jag.'],['da','I dag jeg sover.'],
  ['nb','I  dag sover jeg.'],['nb','I\tdag sover jeg.'],
  ['nb','Jeg ikke sover.'],['sv','Inte jag sover.'],['sv','Sover jag.'],['sv','Jag sover?'],
  ['sv','Jag sover inte inte.'],['sv','Jag sover och jag sover.'],
  ['sv','Om jag sover.'],['sv','Jag sover hemma.'],['sv','Jag sover jag.'],
]) {
  const result=controlled(text,language,data);
  assert.equal(result.text,text,text);
  assert.equal(result.status,'unsupported',text);
  assert.equal(result.sentences[0].status,'abstained');
}
const other=controlled('Jeg gjør.','nb',data);
assert.deepEqual(other.sentences[0].reasonCodes,['unsupported_predicate']);
assert.equal(other.lexicalSuggestions.text,'Jeg gør.');
const restricted=clauseBundle();
restricted.controlled_clauses.patterns=['declarative_present_intransitive'];
assert.equal(controlled('Sover jag?','sv',restricted).status,'unsupported');
assert.equal(controlled('Jag sover.','sv',restricted).status,'draft');
const withheld=clauseBundle();
withheld.controlled_clauses.predicates=[];
assert.equal(controlled('Jag sover.','sv',withheld).status,'unsupported');
''')

    def test_controlled_boundaries_preserve_sentences_and_never_detach_wrapped_grammar(self):
        self.node(r'''
const text=' \tJag sover.\r\n  Jag sover okänt. \nSover jag inte?\t';
const result=controlled(text);
assert.equal(result.text,' \tJeg sover.\r\n  Jag sover okänt. \nSover jeg ikke?\t');
assert.equal(result.status,'partial');
assert.deepEqual(result.sentences.map(sentence=>sentence.status),['draft','abstained','draft']);
assert.equal(result.counts.draftSentences,2);
assert.equal(result.counts.abstainedSentences,1);
for (const text of ['Jag sover\ninte.','Om\nJag sover.','Jag\nsover.',
  'Jag sover\r\ninte.','Jag sover\u2028inte.','Jag sover\u2029inte.',
  'Jag sover\nJag sover.','Jag sover..','Jag sover?!','Jag sover…',
  'Dr. Jag sover.','Jag sover t.ex. Jag sover.','Jag sover ex. Jag sover.',
  'Jag sover.\u200dJag sover.']) {
  const result=controlled(text);
  assert.equal(result.text,text,text);
  assert.equal(result.status,'unsupported',text);
}
const wrapped=controlled('Jag sover\ninte.\nJag sover.');
assert.equal(wrapped.status,'partial');
assert.equal(wrapped.text,'Jag sover\ninte.\nJeg sover.');
const lines=controlled('\nJag sover.\n\nJag sover.\r\n');
assert.equal(lines.text,'\nJeg sover.\n\nJeg sover.\r\n');
assert.equal(lines.sentences.length,2);
const repeated=controlled('Jag sover!! Jag sover.');
assert.equal(repeated.text,'Jag sover!! Jeg sover.');
assert.equal(repeated.status,'partial');
const unicode=controlled('  I ga\u030ar sov jeg.\n','nb');
assert.equal(unicode.status,'draft');
const temporal=unicode.sentences[0].decisions.find(decision=>decision.slot==='temporal');
assert.equal(temporal.sourceStart,2);
assert.equal(temporal.sourceEnd,8);
assert.equal(temporal.sourceText,'I ga\u030ar');
assert.equal(temporal.targetText,'I går');
''')

    def test_controlled_protected_spans_and_hostile_text_abstain_as_whole_clauses(self):
        self.node(r'''
for (const text of ['Jag sover 12,50.','Jag sover 2026-11-12.',
  'Jag sover https://example.test/sover?x=1.','Jag sover jag@example.test.',
  'Jag sover www.example.test.','Jag sover `inte`.','Jag sover ```\ninte\n```.',
  'Jag sover ~~~\ninte\n~~~.','Jag sover `inte','Jag sover 💧.']) {
  const result=controlled(text);
  assert.equal(result.text,text,text);
  assert.equal(result.status,'unsupported',text);
  assert(result.sentences.every(sentence=>sentence.status==='abstained'));
}
const url=controlled('Jag sover https://example.test/a.\nJag sover.');
assert.equal(url.text,'Jag sover https://example.test/a.\nJag sover.');
assert.equal(url.status,'unsupported');
globalThis.translationAttack=false;
const hostile='<img src=x onerror="globalThis.translationAttack=true"> Jag sover.';
const result=controlled(hostile);
assert.equal(result.text,hostile);
assert.equal(result.status,'unsupported');
assert.equal(globalThis.translationAttack,false);
// Repeated valid clauses exercise the bounded parser's sentence walk near the
// input limit; a single long unknown clause also remains one exact abstention.
const many='Jag sover. '.repeat(1800);
const batch=controlled(many);
assert.equal(batch.sentences.length,1800);
assert.equal(batch.text,'Jeg sover. '.repeat(1800));
const unknown='x'.repeat(api.MAX_TEXT_LENGTH);
assert.equal(controlled(unknown).text,unknown);
''')

    def test_bokmal_selected_bread_object(self):
        self.node(r'''
const data=JSON.parse(require('node:fs').readFileSync('./learner-site/data/translation.json','utf8'));
for (const verb of ['spiser','spiste']) for (const negation of ['', ' ikke']) {
  for (const [source,target] of [
    [`Dere ${verb}${negation} brød.`,`Ni ${verb}${negation} brød.`],
    [`${verb[0].toUpperCase()+verb.slice(1)} dere${negation} brød?`,`${verb[0].toUpperCase()+verb.slice(1)} ni${negation} brød?`],
    [`${verb==='spiser'?'I dag':'I går'} ${verb} dere${negation} brød.`,`${verb==='spiser'?'I dag':'I går'} ${verb} ni${negation} brød.`],
  ]) {
    const result=controlled(source,'nb',data);
    assert.equal(result.status,'draft',source); assert.equal(result.text,target);
    for (const decision of result.sentences[0].decisions)
      assert.equal(source.slice(decision.sourceStart,decision.sourceEnd),decision.sourceText);
  }
}
for (const [text,target] of [['Dere spiser brød.','Ni spiser brød.'],
  ['Spiser dere ikke brød?','Spiser ni ikke brød?'], ['I går spiste dere brød.','I går spiste ni brød.'],
  ['Jeg spiste ikke brød.','Jeg spiste ikke brød.']]) {
  const result=controlled(text,'nb',data);
  assert.equal(result.status,'draft',text); assert.equal(result.text,target);
  for (const decision of result.sentences[0].decisions)
    assert.equal(text.slice(decision.sourceStart,decision.sourceEnd),decision.sourceText);
}
for (const candidate of ['usl02_core_eat','usl02_core_bread']) {
  const changed=structuredClone(data);
  const predicate=changed.controlled_clauses.predicates.find(p=>p.candidate_id==='usl02_core_eat');
  const id=candidate==='usl02_core_eat'?predicate.mapping_ids[0]:predicate.object_mapping_ids[0];
  changed.mappings.find(row=>row.id===id).source_refs[0].source_sense_id='different-sense';
  assert.throws(()=>api.createTranslator(changed),error=>error.code==='invalid_bundle');
}
const mixed='💤 Jeg spiser brød! Jeg spiser fisk. I går spiste dere ikke brød.';
const held=controlled(mixed,'nb',data);
assert.equal(held.text,mixed);
assert(held.sentences.every(sentence => sentence.status === 'abstained'));
assert.equal(controlled('I går spiste dere ikke brød.','nb',data).text,'I går spiste ni ikke brød.');
for (const [language,text] of [['nb','Jeg spiser fisk.'],['nb','Jeg spiser.'],
  ['nb','Jeg spise brød.'],['nb','Spis brød!'],['nb','Jeg spiser brød og fisk.'],
  ['nb','Jeg spiser `brød`.'],['nb','Jeg spiser brød ikke.'],
  ['sv','Jag spiser brød.'],['da','Jeg spiser brød.']]) {
  const result=controlled(text,language,data);
  assert.equal(result.status,'unsupported',text); assert.equal(result.text,text);
}
''')

    def test_controlled_bundle_contract_fails_closed_on_drift(self):
        self.node(r'''
const changes=[
  data=>data.controlled_clauses.schema='unknown',
  data=>data.controlled_clauses.evidence_class='source_attested',
  data=>data.controlled_clauses.grammar_input_refs=[],
  data=>data.controlled_clauses.grammar_input_refs=[{path:input.path,sha256:'b'.repeat(64)}],
  data=>data.controlled_clauses.patterns=['any_sentence'],
  data=>data.controlled_clauses.patterns.push(data.controlled_clauses.patterns[0]),
  data=>data.controlled_clauses.predicates[0].mapping_ids=['missing'],
  data=>data.controlled_clauses.predicates[0].mapping_ids=['da-present'],
  data=>data.controlled_clauses.predicates[0].candidate_id='other',
  data=>data.controlled_clauses.predicates[0].intent_id='other',
  data=>data.controlled_clauses.predicates[0].source_language='nn',
  data=>data.controlled_clauses.predicates[0].source_slot='past',
  data=>data.controlled_clauses.predicates[0].frame='transitive',
  data=>data.controlled_clauses.predicates[0].origin='generated_frame_guess',
  data=>data.controlled_clauses.predicates[0].scope_input_ref={path:'missing.json',sha256:hash},
  data=>data.controlled_clauses.predicates[0].input_refs=[],
  data=>data.controlled_clauses.predicates[0].frame_evidence_class='human_reviewed',
  data=>data.controlled_clauses.predicates[0].scope_record_sha256='bad',
  data=>data.controlled_clauses.predicates[0].temporal_mapping_ids=['nb-today'],
  data=>data.controlled_clauses.predicates[0].temporal_mapping_ids=['sv-subject'],
  data=>data.controlled_clauses.predicates.push(data.controlled_clauses.predicates[0]),
];
for (const change of changes) {
  const data=clauseBundle();
  change(data);
  assert.throws(()=>api.createTranslator(data),error=>error.code==='invalid_bundle',String(change));
}
const data=clauseBundle();
const engine=api.createTranslator(data);
data.controlled_clauses.predicates=[];
data.controlled_clauses.patterns=[];
assert.equal(engine.translate({sourceLanguage:'sv',text:'Jag sover.',mode:'controlled'}).status,'draft');
''')

    def test_committed_controlled_contract_matches_bound_frames_without_broadening_coverage(self):
        self.node(r'''
const fs=require('node:fs');
const data=JSON.parse(fs.readFileSync('./learner-site/data/translation.json','utf8'));
assert(data.controlled_clauses);
for (const [language,text,target] of [
  ['sv','Jag sover inte.','Jeg sover ikke.'],['da','Jeg sover ikke.','Jeg sover ikke.'],
  ['nb','Jeg sover ikke.','Jeg sover ikke.'],['nb','Dere sover ikke.','Ni sover ikke.'],
  ['nb','Sov han ikke?','Sov han ikke?'],['nb','I går sov jeg.','I går sov jeg.'],
  ['nb','I dag sov dere ikke.','I dag sov ni ikke.'],
  ['da','I dag sover jeg.','I dag sover jeg.'],
  ['sv','Jag sov.','Jeg sov.'],['sv','Jag sov inte.','Jeg sov ikke.'],
  ['sv','Sov jag?','Sov jeg?'],['sv','Sov jag inte?','Sov jeg ikke?'],
  ['da','Jeg sov.','Jeg sov.'],['da','Jeg sov ikke.','Jeg sov ikke.'],
  ['da','Sov jeg?','Sov jeg?'],['da','Sov jeg ikke?','Sov jeg ikke?'],
  ['da','I går sov jeg ikke.','I går sov jeg ikke.'],
  ['da','I dag sov jeg.','I dag sov jeg.'],
]) {
  const result=controlled(text,language,data);
  assert.equal(result.text,target,text);
  assert.equal(result.status,'draft',text);
  const sentence=result.sentences[0];
  assert.equal(result.completeTranslation,false);
  assert(sentence.grammarInputRefs.every(ref=>data.input_hashes[ref.path]===ref.sha256));
  assert(sentence.predicateInputRefs.every(ref=>data.input_hashes[ref.path]===ref.sha256));
  assert.equal(data.input_hashes[sentence.predicateScopeInputRef.path],sentence.predicateScopeInputRef.sha256);
}
for (const [language,text] of [['nb','Jeg gjør.'],['nb','I går sover jeg.'],
  ['nb','I morgen sov jeg.'],['sv','De sover.'],['sv','Er sover.'],['da','I sover.'],
  ['sv','I dag sover jag.'],['sv','I går sov jag.'],['sv','I dag sov jag.'],
  ['da','I morgen sov jeg.'],['da','I går jeg sov.'],
  ['sv','Jag sova.'],['da','Jeg sove.'],['sv','Sov!'],['da','Sov!'],
  ['sv','Jag sovs.'],['da','Jeg soves.'],
  ['sv','Jag har sovit.'],['da','Jeg har sovet.'],
  ['sv','att jag sov'],['da','at jeg sov'],
  ['sv','Jag inte sov.'],['da','Jeg ikke sov.'],
  ['sv','Jag sov hemma.'],['da','Jeg sov hjemme.'],
  ['sv','Jag sov jag.'],['da','Jeg sov jeg.']]) {
  const result=controlled(text,language,data);
  assert.equal(result.text,text);
  assert.equal(result.status,'unsupported',text);
  assert.equal(result.sentences[0].decisions.length,0,text);
}
assert.equal(data.capabilities.sentence_translation,false);
const other=controlled('Jeg gjør.','nb',data);
assert.equal(other.lexicalSuggestions.text,'Jeg gør.');
assert.deepEqual(other.sentences[0].reasonCodes,['unsupported_predicate']);
// Every licensed finite mapping must be reachable through a complete frame,
// while the separate existing test covers all lexical mappings in the bundle.
for (const predicate of data.controlled_clauses.predicates) {
  const subject=predicate.source_language==='sv'?'Jag':'Jeg';
  for (const id of predicate.mapping_ids) {
    const mapping=data.mappings.find(row=>row.id===id);
    const object=predicate.frame==='selected_bread_object'?' brød':'';
    const result=controlled(subject+' '+mapping.source_text+object+'.',predicate.source_language,data);
    assert.equal(result.status,'draft',id);
    assert(result.sentences[0].decisions.some(decision=>decision.selectedMappingId===id),id);
  }
}
''')

    def test_committed_past_clauses_preserve_mixed_text_and_original_utf16_offsets(self):
        self.node(r'''
const fs=require('node:fs');
const data=JSON.parse(fs.readFileSync('./learner-site/data/translation.json','utf8'));
const text=' \tJag sov inte.\r\n💤 Jag sova.\nSov jag?\t';
const result=controlled(text,'sv',data);
assert.equal(result.text,' \tJeg sov ikke.\r\n💤 Jag sova.\nSov jeg?\t');
assert.equal(result.status,'partial');
assert.deepEqual(result.sentences.map(row=>row.status),['draft','abstained','draft']);
assert.equal(result.sentences[1].sourceText,'💤 Jag sova.');
assert.equal(result.sentences[1].targetText,'💤 Jag sova.');
assert.equal(result.sentences[2].sourceStart,text.indexOf('Sov jag?'));
for (const index of [0,2]) assert.equal(result.sentences[index].tense,'past');
assert.deepEqual(result.sentences[0].ruleIds,['declarative_past_intransitive']);
assert.deepEqual(result.sentences[2].ruleIds,['question_past_intransitive']);
const decomposed=' \tI ga\u030ar sov jeg ikke.\r\n';
const danish=controlled(decomposed,'da',data);
assert.equal(danish.text,' \tI går sov jeg ikke.\r\n');
assert.equal(danish.status,'draft');
assert.deepEqual(danish.sentences[0].ruleIds,['temporal_v2_past_intransitive']);
const temporal=danish.sentences[0].decisions.find(row=>row.slot==='temporal');
assert.equal(temporal.sourceStart,2);
assert.equal(decomposed.slice(temporal.sourceStart,temporal.sourceEnd),'I ga\u030ar');
assert.equal(temporal.targetText,'I går');
''')


if __name__ == '__main__':
    unittest.main()
