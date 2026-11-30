#!/usr/bin/env python3
"""Check the public canonical-edition binding using a metadata-only fixture."""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LearnerEditionContractTests(unittest.TestCase):
    def test_fixture_binding_routes_and_progress_migration(self):
        self.assertIsNotNone(shutil.which("node"), "Node.js is required; CI provisions Node 22.")
        source = r'''
const assert = require('node:assert/strict');
const api = require('./learner-site/edition-contract.js');
const fixture = {
  edition_status: 'canonical',
  edition_id: 'fixture-edition-id',
  downloads: {
    fresh_apkg: './downloads/fixture-fresh.apkg',
    upgrade_apkg: './downloads/fixture-upgrade.apkg',
    tsv: './downloads/fixture.tsv',
    readme: './downloads/README.txt',
    manifest: './downloads/manifest.json',
    external: 'https://example.invalid/package.apkg',
    absolute: '/outside/package.apkg',
    traversal: './downloads/../../private.apkg',
  },
  progress_migration_from: ['uscan-historical-v1-learning-v1', 'invalid-key',
    'uscan-historical-v1-learning-v1'],
};
assert.equal(api.isCanonicalEdition(fixture), true);
assert.equal(api.isCanonicalEdition({...fixture, edition_id: ''}), false);
assert.equal(api.isCanonicalEdition({...fixture, edition_status: 'preview'}), false);
assert.deepEqual(api.canonicalDownloads(fixture), {
  fresh_apkg: './downloads/fixture-fresh.apkg',
  upgrade_apkg: './downloads/fixture-upgrade.apkg',
  tsv: './downloads/fixture.tsv',
  readme: './downloads/README.txt',
  manifest: './downloads/manifest.json',
});
assert.deepEqual(api.progressMigrationKeys(fixture), ['uscan-historical-v1-learning-v1']);
assert.deepEqual(api.progressMigrationKeys({...fixture, edition_status: 'preview'}), []);
console.log('canonical edition contract assertions passed');
'''
        result = subprocess.run(["node", "-e", source], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("canonical edition contract assertions passed", result.stdout)

    def test_app_uses_metadata_routes_and_isolated_progress_key(self):
        app = (ROOT / "learner-site/app.js").read_text("utf-8")
        html = (ROOT / "learner-site/index.html").read_text("utf-8")
        self.assertLess(html.index("./localization.js"), html.index("./app.js"))
        self.assertLess(html.index("./edition-contract.js"), html.index("./app.js"))
        self.assertIn("canonicalDownloads()[key === 'apkg' ? 'fresh_apkg' : key]", app)
        self.assertIn("const manifestUrl = canonicalEdition() ? canonicalDownloads().manifest", app)
        self.assertNotIn("canonicalDownloads()[key === 'apkg' ? 'fresh_apkg' : key] ||", app)
        self.assertIn("['fresh_apkg', 'Fresh collection deck'", app)
        self.assertIn("['upgrade_apkg', 'Upgrade deck'", app)
        self.assertIn("if (!encoded && canonicalEdition())", app)
        self.assertIn("localStorage.getItem(source)", app)
        self.assertIn("uscan-' + (state.curriculum.edition_id || state.curriculum.edition)", app)
        self.assertIn("state.lessonMeta.edition === 'historical-v1.0-experimental-teaching' || canonicalEdition()", app)



if __name__ == "__main__":
    unittest.main()
