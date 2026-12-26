#!/usr/bin/env python3
"""Verify pinned SHA-256 checksums for downloads, beta model, and CI workflows."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_SHA_LINE = re.compile(r"^\s*([0-9a-f]{64})\s{2}(\S+)\s*$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


class DownloadManifestTests(unittest.TestCase):
    def test_downloads_manifest_files_match_disk(self):
        manifest_path = ROOT / "learner-site/downloads/manifest.json"
        manifest = json.loads(manifest_path.read_text("utf-8"))
        files = manifest["files"]
        self.assertTrue(files)
        for name, expected in files.items():
            target = (ROOT / "learner-site/data/curriculum.json"
                      if name == "curriculum.json"
                      else ROOT / "learner-site/downloads" / name)
            self.assertTrue(target.is_file(), f"Missing manifest file: {target}")
            self.assertEqual(sha256_file(target), expected, f"SHA-256 mismatch for {name}")

    def test_beta_model_manifest_matches_disk(self):
        manifest = json.loads((ROOT / "learner-site/data/translation-beta-model.json").read_text("utf-8"))
        self.assertEqual(manifest.get("schema"), 1)
        for role, spec in manifest["files"].items():
            target = ROOT / "learner-site/data/translation-beta-model" / spec["name"]
            self.assertTrue(target.is_file(), f"Missing beta model file for {role}: {target}")
            self.assertEqual(target.stat().st_size, spec["bytes"], f"Byte length mismatch for {role}")
            self.assertEqual(sha256_file(target), spec["sha256"], f"SHA-256 mismatch for {role}")

    def test_workflow_sha256_pins_match_disk(self):
        required_paths = {
            "learner-site/downloads/manifest.json",
            "learner-site/downloads/README.txt",
            "learner-site/downloads/SOURCE_ATTRIBUTION.md",
            "learner-site/downloads/successor/README.txt",
            "learner-site/data/translation-beta-model.json",
            "learner-site/data/translation-beta-model/model.intgemm.alphas.bin",
            "learner-site/data/translation-beta-model/lex.s2t.bin",
            "learner-site/data/translation-beta-model/vocab.spm",
            "learner-site/bergamot/bergamot-translator-worker.wasm",
            "learner-site/bergamot/bergamot-translator-worker.js",
            "learner-site/bergamot/translator-worker.js",
        }
        for workflow_name in ("deploy-pages.yml", "translation-browser.yml"):
            workflow_path = ROOT / ".github/workflows" / workflow_name
            pinned = {}
            for line in workflow_path.read_text("utf-8").splitlines():
                match = WORKFLOW_SHA_LINE.match(line)
                if match:
                    digest, relpath = match.groups()
                    pinned[relpath] = digest
            self.assertTrue(required_paths <= set(pinned),
                            f"{workflow_name} missing required pins: {sorted(required_paths - set(pinned))}")
            for relpath, expected in pinned.items():
                target = ROOT / relpath
                self.assertTrue(target.is_file(), f"{workflow_name} pins missing file: {relpath}")
                self.assertEqual(sha256_file(target), expected,
                                 f"{workflow_name} SHA-256 mismatch for {relpath}")


if __name__ == "__main__":
    unittest.main()
