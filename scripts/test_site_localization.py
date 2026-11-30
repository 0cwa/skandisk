#!/usr/bin/env python3
"""Run the actual locale module and verify source bindings without network data."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

from build_translation_site import ROOT


class SiteLocalizationTests(unittest.TestCase):
    def node(self, source):
        self.assertIsNotNone(shutil.which("node"), "Node.js is required; CI provisions Node 22.")
        result = subprocess.run(["node", "-e", source], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        return result.stdout

    def test_catalog_source_bytes_and_locale_coverage(self):
        catalog = json.loads((ROOT / "learner-site/locales/catalog.json").read_text("utf-8"))
        source = catalog["locales"]["en"]["messages"]
        self.assertTrue(source)
        self.assertEqual(set(catalog["locales"]), {"en", "sv", "da", "nb", "project"})
        for key, message in source.items():
            expected = hashlib.sha256(message["text"].encode("utf-8")).hexdigest()
            self.assertEqual(message["source_sha256"], expected, key)
        for locale, content in catalog["locales"].items():
            self.assertEqual(set(content["messages"]), set(source), locale)
            for key, message in content["messages"].items():
                self.assertEqual(message["source_sha256"], source[key]["source_sha256"], f"{locale}/{key}")
                self.assertEqual(message["evidence_class"], "model_proposed")
        self.assertFalse(catalog["scope"]["full_site_content"])

    def test_public_lesson_locales_preserve_exercises_and_examples(self):
        site = ROOT / "learner-site"
        source = json.loads((site / "lessons.json").read_bytes())["lessons"]
        for locale in ("sv", "da", "nb", "project"):
            with self.subTest(locale=locale):
                copy = json.loads((site / "locales/lessons" / f"{locale}.json").read_bytes())
                self.assertEqual(set(copy), {lesson["id"] for lesson in source})
                for lesson in source:
                    localized = copy[lesson["id"]]
                    self.assertEqual(set(localized), {"title", "summary", "rules", "examples", "quiz"})
                    self.assertTrue(all(isinstance(localized[key], str) and localized[key].strip()
                                        for key in ("title", "summary")))
                    self.assertEqual(len(localized["rules"]), len(lesson["rules"]))
                    self.assertTrue(all(isinstance(rule, str) and rule.strip() for rule in localized["rules"]))
                    self.assertEqual(len(localized["examples"]), len(lesson["examples"]))
                    for original, example in zip(lesson["examples"], localized["examples"], strict=True):
                        fields = {"translation", "note"}
                        if locale == "project" and (original["pattern"] or original["form"] == "ni → you (plural subject)"):
                            fields.add("displayForm")
                            self.assertTrue(example["displayForm"].strip())
                            self.assertNotEqual(example["displayForm"], original["form"])
                        self.assertEqual(set(example), fields)
                        for key in ("translation", "note"):
                            value = example[key]
                            self.assertIsInstance(value, str)
                            self.assertEqual(bool(value.strip()), bool(original.get(key, "").strip()))
                    quiz = localized["quiz"]
                    self.assertEqual(set(quiz), {"question", "options", "explanation"})
                    self.assertEqual(len(quiz["options"]), len(lesson["quiz"]["options"]))
                    self.assertTrue(all(isinstance(text, str) and text.strip()
                                        for text in [quiz["question"], quiz["explanation"], *quiz["options"]]))

    def test_0_2_locales_are_bound_to_exact_compatible_course_content(self):
        result = subprocess.run([sys.executable, "scripts/build_0_2_lesson_locales.py", "--check"],
                                cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        source_path = ROOT / "learner-site/lessons-0.2.json"
        source = json.loads(source_path.read_bytes())
        locale_root = ROOT / "learner-site/locales/lessons/machine-recommended-0.2"
        self.assertEqual(source["edition"], "machine-recommended-0.2")
        for locale in ("sv", "da", "nb", "project"):
            with self.subTest(locale=locale):
                bundle = json.loads((locale_root / f"{locale}.json").read_bytes())
                self.assertEqual(bundle["edition"], source["edition"])
                self.assertEqual(bundle["source_sha256"], hashlib.sha256(source_path.read_bytes()).hexdigest())
                copies = bundle["lessons"]
                self.assertEqual(set(copies), {lesson["id"] for lesson in source["lessons"]})
                self.assertEqual(sum(copy["title"] is not None for copy in copies.values()), 14)
                self.assertEqual(sum(copy["summary"] is not None for copy in copies.values()),
                                 9 if locale == "project" else 14)
                self.assertEqual(sum(value is not None for copy in copies.values()
                                     for value in copy["rules"]), 35 if locale == "project" else 60)
                self.assertEqual(sum(copy["quiz"] is not None for copy in copies.values()),
                                 6 if locale == "project" else 14)
                for lesson in source["lessons"]:
                    copy = copies[lesson["id"]]
                    self.assertEqual(len(copy["rules"]), len(lesson["rules"]))
                    self.assertEqual(len(copy["examples"]), len(lesson["examples"]))

    def test_locale_resolution_preserves_bokmal_nynorsk_distinction(self):
        self.node(r"""
const assert = require('node:assert/strict');
const api = require('./learner-site/localization.js');
assert.equal(api.normalizeLocale('sv-SE'), 'sv');
assert.equal(api.normalizeLocale('no-NO'), 'nb');
assert.equal(api.normalizeLocale('nb-NO'), 'nb');
assert.equal(api.normalizeLocale('nn-NO'), null);
assert.equal(api.normalizeLocale('x-skandisk'), 'project');
assert.equal(api.normalizeLocale('project'), 'project');
assert.equal(api.normalizeLocale('not-a-locale'), null);
assert.equal(api.resolveLocale({urlLocale:'da', storedLocale:'nb', browserLanguages:['sv-SE']}).locale, 'da');
assert.equal(api.resolveLocale({storedLocale:'nb', browserLanguages:['sv-SE']}).locale, 'nb');
assert.equal(api.resolveLocale({storedLocale:'invalid', browserLanguages:['nn-NO','sv-SE']}).locale, 'sv');
assert.equal(api.resolveLocale({browserLanguages:['nn-NO']}).locale, 'en');
const invalid = api.resolveLocale({urlLocale:'nn', storedLocale:'sv'});
assert.equal(invalid.locale, 'en');
assert.equal(invalid.invalidUrl, true);
const link = new URL(api.withLocale('https://example.test/studio/?mode=preview#learn/nouns','da'));
assert.equal(link.pathname, '/studio/');
assert.equal(link.searchParams.get('mode'), 'preview');
assert.equal(link.searchParams.get('lang'), 'da');
assert.equal(link.hash, '#learn/nouns');
assert.throws(() => api.withLocale('https://example.test/', 'nn'));
""")

    def test_catalog_validation_placeholders_and_explicit_fallback(self):
        self.node(r"""
const assert = require('node:assert/strict');
const api = require('./learner-site/localization.js');
const original = require('./learner-site/locales/catalog.json');
const catalog = api.validateCatalog(structuredClone(original));
const count = Object.keys(catalog.locales.en.messages).length;
for (const locale of ['en','sv','da','nb','project']) {
  assert.equal(api.coverage(catalog, locale).available, count);
  assert.equal(api.coverage(catalog, locale).fallback, 0);
}
const fallback = structuredClone(catalog);
fallback.locales.project.messages = {};
api.validateCatalog(fallback);
const key = Object.keys(catalog.locales.en.messages).find(k=>api.placeholders(catalog.locales.en.messages[k].text).length === 0);
const result = api.message(fallback, 'project', key);
assert.equal(result.text, fallback.locales.en.messages[key].text);
assert.equal(result.lang, 'en');
assert.equal(result.locale, 'en');
assert.equal(result.fallback, true);
assert.equal(api.coverage(fallback, 'project').fallback, count);
assert.equal(api.coverage(fallback, 'project').fullSiteContent, false);
const absent = structuredClone(catalog);
delete absent.locales.sv.messages[key];
api.validateCatalog(absent);
assert.equal(api.message(absent, 'sv', key).fallback, true);
const template = Object.keys(catalog.locales.en.messages).find(k=>api.placeholders(catalog.locales.en.messages[k].text).length);
const parameters = Object.fromEntries(api.placeholders(catalog.locales.en.messages[template].text).map(k=>[k,'<img src=x onerror=alert(1)>']));
assert.ok(api.message(catalog, 'sv', template, parameters).text.includes('<img src=x onerror=alert(1)>'));
assert.throws(()=>api.message(catalog, 'sv', template, {}), /parameters/);
assert.throws(()=>api.message(catalog, 'sv', key, {unexpected:1}), /parameters/);
assert.throws(()=>api.message(catalog, 'sv', 'constructor'), /Unknown/);
const drift = structuredClone(catalog);
drift.locales.sv.messages[template].text += ' {unregisteredSlot}';
assert.throws(()=>api.validateCatalog(drift), /placeholder/);
const stale = structuredClone(catalog);
stale.locales.sv.messages[key].source_sha256 = '0'.repeat(64);
assert.throws(()=>api.validateCatalog(stale), /stale source/);
const promoted = structuredClone(catalog);
promoted.locales.sv.messages[key].evidence_class = 'human_reviewed';
assert.throws(()=>api.validateCatalog(promoted), /evidence/);
""")

    def test_locale_switch_remains_usable_when_browser_storage_fails(self):
        self.node(r"""
const assert = require('node:assert/strict');
const api = require('./learner-site/localization.js');
const catalog = require('./learner-site/locales/catalog.json');
class Element {
  constructor(){this.textContent='';this.dataset={};this.attrs={};this.listeners={};this.children=[];this.value='';}
  setAttribute(k,v){this.attrs[k]=v;}
  getAttribute(k){return this.attrs[k];}
  append(v){this.children.push(v);}
  replaceChildren(...values){this.children=values;}
  addEventListener(k,v){this.listeners[k]=v;}
}
const localized = new Element(); localized.dataset.i18n = 'nav.words';
const select = new Element();
const status = new Element();
const legacy = new Element();
const warning = new Element();
const link = new Element(); link.dataset.localeHref = './index.html#words';
const groups = {'[data-i18n]':[localized],'[data-locale-selector]':[select],
 '[data-localization-status]':[status],'[data-legacy-fallback]':[legacy],
 '[data-locale-warning]':[warning],'[data-locale-href]':[link]};
const events = [];
const document = {documentElement:{dataset:{}}, baseURI:'https://example.test/studio/translation.html',
 querySelectorAll:q=>groups[q]||[], createElement:()=>new Element(), dispatchEvent:e=>events.push(e)};
const location = {href:'https://example.test/studio/?mode=dev#learn/nouns'};
const history = {state:{saved:true},replaceState:(state,unused,url)=>{location.href=url;}};
const environment = {document,location,history,navigator:{languages:['sv-SE']},
 localStorage:{getItem(){throw new Error('unavailable');},setItem(){throw new Error('unavailable');}},
 CustomEvent:class{constructor(type,options){this.type=type;this.detail=options.detail;}},addEventListener(){}};
const controller = api.createController(catalog,environment);
assert.equal(controller.locale,'sv');
assert.equal(status.hidden,true, 'a loaded catalog should not show a site translation count');
assert.equal(select.children.length,5);
assert.equal(localized.lang,'sv');
controller.setLocale('project');
assert.equal(controller.locale,'project');
assert.equal(status.hidden,true);
assert.equal(localized.lang,'x-skandisk');
assert.equal(localized.dataset.translationFallback,'false');
assert.equal(document.documentElement.lang,'x-skandisk');
assert.equal(new URL(location.href).hash,'#learn/nouns');
assert.equal(new URL(location.href).searchParams.get('mode'),'dev');
assert.equal(new URL(location.href).searchParams.get('lang'),'project');
assert.equal(new URL(link.href).hash,'#words');
assert.equal(new URL(link.href).searchParams.get('lang'),'project');
assert.equal(select.value,'project');
assert.equal(events.at(-1).type,'uscan:localechange');
assert.equal(events.at(-1).detail.locale,'project');
controller.setLocale('nn');
assert.equal(controller.locale,'en');
assert.equal(warning.hidden,false);
""")

    def test_new_browser_modules_parse_in_supported_runtime(self):
        for path in ("learner-site/localization.js", "learner-site/translation-ui.js"):
            result = subprocess.run(["node", "--check", path], cwd=ROOT, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
