#!/usr/bin/env python3
"""Verify the opt-in gate and collapsed default for learner-site/translation-beta.js."""
from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BetaHtmlParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.enable_attrs = None
        self.candidate_attrs = None

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        if tag == "input" and attr_map.get("id") == "beta-enable":
            self.enable_attrs = attr_map
        if tag == "details" and attr_map.get("id") == "beta-candidate":
            self.candidate_attrs = attr_map


class TranslationBetaGateTests(unittest.TestCase):
    def test_translation_html_keeps_pilot_opt_in_and_candidate_collapsed(self):
        html_text = (ROOT / "learner-site/translation.html").read_text("utf-8")
        parser = BetaHtmlParser()
        parser.feed(html_text)
        parser.close()
        self.assertIsNotNone(parser.enable_attrs, "Missing #beta-enable checkbox")
        self.assertEqual(parser.enable_attrs.get("type"), "checkbox")
        self.assertNotIn("checked", parser.enable_attrs)
        self.assertEqual(parser.enable_attrs.get("autocomplete"), "off")
        self.assertIsNotNone(parser.candidate_attrs, "Missing #beta-candidate details element")
        self.assertNotIn("open", parser.candidate_attrs)
        self.assertIn("hidden", parser.candidate_attrs)
        self.assertIn("2026-12-01", html_text)
        self.assertIn("not a general Skandisk translator", html_text)

    def test_translation_beta_js_does_not_fetch_before_opt_in_and_loads_locally_after(self):
        self.assertIsNotNone(shutil.which("node"), "Node.js is required; CI provisions Node 22.")
        node_script = r"""
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = process.cwd();
const betaSource = fs.readFileSync(path.join(root, 'learner-site/translation-beta.js'), 'utf8')
  .replace(/import\.meta\.url/g, JSON.stringify('https://skandisk.org/translation-beta.js'));

class FakeElement {
  constructor(id) {
    this.id = id;
    this.hidden = false;
    this.open = false;
    this.checked = false;
    this.textContent = '';
    this.lang = '';
    this.listeners = new Map();
  }
  addEventListener(type, fn) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(fn);
  }
  dispatchEvent(event) {
    for (const fn of this.listeners.get(event.type) || []) fn(event);
  }
}

const elements = {
  '#translation-form': new FakeElement('translation-form'),
  '#beta-enable': new FakeElement('beta-enable'),
  '#beta-status': new FakeElement('beta-status'),
  '#beta-result': new FakeElement('beta-result'),
  '#beta-output': new FakeElement('beta-output'),
  '#beta-candidate': new FakeElement('beta-candidate'),
  '#beta-candidate-text': new FakeElement('beta-candidate-text'),
};
elements['#beta-result'].hidden = true;
elements['#beta-candidate'].hidden = true;

const fetches = [];
const workers = [];

class FakeWorker {
  constructor(url) {
    this.url = String(url);
    this.listeners = new Map();
    workers.push(this);
  }
  addEventListener(type, fn) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(fn);
  }
  postMessage({id, name}) {
    const emit = (payload) => {
      for (const fn of this.listeners.get('message') || []) fn({data: payload});
    };
    if (name === 'initialize' || name === 'loadTranslationModel') {
      queueMicrotask(() => emit({id, result: true}));
    } else if (name === 'translate') {
      queueMicrotask(() => emit({id, result: [{target: {text: 'pilot-draft'}}]}));
    }
  }
  terminate() {}
}

async function fakeFetch(url, options = {}) {
  const target = new URL(String(url));
  fetches.push({url: target.toString(), options});
  assert.equal(target.origin, 'https://skandisk.org');
  if (target.pathname === '/data/translation-beta-model.json') {
    const text = fs.readFileSync(path.join(root, 'learner-site/data/translation-beta-model.json'), 'utf8');
    return {ok: true, async json() { return JSON.parse(text); }};
  }
  assert.equal(options.redirect, 'error');
  assert.ok(target.pathname.startsWith('/data/translation-beta-model/'));
  const rel = target.pathname.slice(1);
  const buf = fs.readFileSync(path.join(root, 'learner-site', rel));
  const ab = buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
  return {ok: true, async arrayBuffer() { return ab; }};
}

const context = {
  URL,
  Set,
  Map,
  Promise,
  Uint8Array,
  Array,
  Number,
  Error,
  setTimeout,
  clearTimeout,
  crypto: {subtle: crypto.webcrypto.subtle},
  fetch: fakeFetch,
  Worker: FakeWorker,
  document: {querySelector: (selector) => elements[selector] || null},
};

vm.runInNewContext(betaSource, context);

(async () => {
  const detail = {
    request: {text: 'Hon somnar.', sourceLanguage: 'sv'},
    controlled: () => ({status: 'unsupported', counts: {draftSentences: 0}, text: 'Hon somnar.'}),
  };

  // 1. Default unchecked state: zero fetches and zero worker creation.
  elements['#translation-form'].dispatchEvent({type: 'uscan:translation', detail});
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(fetches.length, 0);
  assert.equal(workers.length, 0);
  assert.equal(elements['#beta-result'].hidden, true);
  assert.equal(elements['#beta-candidate'].hidden, true);
  assert.equal(elements['#beta-candidate'].open, false);

  // 2. Opt-in triggers same-origin SHA-256 verified load and keeps candidate collapsed.
  elements['#beta-enable'].checked = true;
  elements['#beta-enable'].dispatchEvent({type: 'change'});
  await new Promise(resolve => setTimeout(resolve, 80));
  assert.equal(fetches.length, 4);
  assert.equal(workers.length, 1);
  assert.equal(elements['#beta-result'].hidden, false);
  assert.equal(elements['#beta-output'].textContent, 'Hon somnar.');
  assert.equal(elements['#beta-candidate'].hidden, false);
  assert.equal(elements['#beta-candidate'].open, false);
  assert.equal(elements['#beta-candidate-text'].textContent, 'pilot-draft');

  // 3. Disabling resets and closes session.
  elements['#beta-enable'].checked = false;
  elements['#beta-enable'].dispatchEvent({type: 'change'});
  assert.equal(elements['#beta-result'].hidden, true);
  assert.equal(elements['#beta-candidate'].hidden, true);
  assert.equal(elements['#beta-candidate'].open, false);
  console.log('beta opt-in gate assertions passed');
})().catch(error => { console.error(error); process.exit(1); });
"""
        result = subprocess.run(["node", "-e", node_script], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertIn("beta opt-in gate assertions passed", result.stdout)


if __name__ == "__main__":
    unittest.main()
