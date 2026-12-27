#!/usr/bin/env python3
"""Presentation boundary regressions: content preservation and closed packages."""
import copy
from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import uscan_skandisk_presentation_v11 as presentation


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.images = []
        self.meta = []

    def handle_starttag(self, tag, attrs):
        if tag in {"link", "a"}:
            self.links.append(dict(attrs))
        if tag == "img":
            self.images.append(dict(attrs))
        if tag == "meta":
            self.meta.append(dict(attrs))


class PresentationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.identity = copy.deepcopy(json.loads(presentation.IDENTITY.read_bytes()))
        self.identity_path = self.root / "identity.json"
        self.identity_path.write_bytes(presentation.json_bytes(self.identity))
        self.curriculum = {
            "schema": "uscan_learner_edition_0_2", "title": "Universal Skandinavian",
            "edition": "machine-recommended-0.2", "edition_id": "machine-recommended-0.2",
            "description": "Universal Skandinavian learner inventory",
            "counts": {"total": 2, "recognition_cards": 2, "audio": 1},
            "entries": [
                {"candidate_id": "usc10_1", "note_guid": "stable-guid-1", "form": "ni",
                 "learning_sequence": 1, "english_gloss": "you (plural)",
                 "selected_source_basis": {"note": "Native evidence does not attest a Universal Skandinavian form."}},
                {"candidate_id": "usc10_2", "note_guid": "stable-guid-2", "form": "hus",
                 "learning_sequence": 2, "english_gloss": "house", "audio_filename": "item.wav"},
            ],
            "downloads": {"apkg": "./downloads/universal-skandinavian-learner.apkg",
                          "tsv": "./downloads/universal-skandinavian-learner.tsv",
                          "readme": "./downloads/README.txt", "manifest": "./downloads/manifest.json"},
        }
        self.fixtures = {
            "index.html": b'''<!doctype html><html lang="en"><head><meta name="description" content="Original"><title>Universal Skandinavian</title></head><body><header><a class="brand" href="#start" aria-label="Universal Skandinavian home"><span>Old</span></a></header><main></main><noscript><a href="./downloads/universal-skandinavian-preview.tsv">TSV</a></noscript></body></html>''',
            "app.js": b'''const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let progressKey = 'uscan-historical-v1-learning-v1';
document.title = 'Universal Skandinavian';
const packageUrl = './downloads/universal-skandinavian-learner.apkg';
''',
            "styles.css": b"body{font-family:system-ui}",
            "media/item.wav": b"unchanged-citation-media",
            "data/curriculum.json": presentation.json_bytes(self.curriculum),
            "downloads/universal-skandinavian-learner.apkg": b"old-package",
            "downloads/universal-skandinavian-learner.tsv": b"#deck:Universal Skandinavian::Historical text preview\nGUID\tFORM\nstable-guid-1\tni\n",
            "downloads/README.txt": b"Universal Skandinavian learner package\n",
            "downloads/manifest.json": b'{"schema":"historical-download-evidence"}\n',
        }
        for name, data in self.fixtures.items():
            presentation._write(self.source, name, data)
        self.write_manifest()

    def tearDown(self):
        self.temporary.cleanup()

    def write_manifest(self, **changes):
        manifest = {"schema": "uscan_learner_site_edition_0_2", "edition": "machine-recommended-0.2",
                    "counts": self.curriculum["counts"],
                    "files": {name: presentation.sha(data) for name, data in self.fixtures.items()}}
        manifest.update(changes)
        (self.source / "site-manifest.json").write_bytes(presentation.json_bytes(manifest))

    @staticmethod
    def fake_anki(apkg, tsv, identity):
        # The package transformer has its own binary/import regressions. This
        # boundary test ensures its results are named, linked and hash-bound.
        return {"apkg": b"branded-" + apkg,
                "tsv": tsv.replace(b"Universal Skandinavian", identity["name"].encode()) if tsv else None,
                "receipt": {"note_guids_preserved": True, "deck_names": {"old": "new"}}}

    def build(self, name="output", **kwargs):
        output = self.root / name
        manifest = presentation.build(self.source, output, identity_path=self.identity_path,
                                      anki_transform=self.fake_anki, **kwargs)
        return output, manifest

    def test_closed_output_preserves_records_order_sources_and_legacy_media_downloads(self):
        before = {p.relative_to(self.source).as_posix(): p.read_bytes()
                  for p in self.source.rglob("*") if p.is_file()}
        output, manifest = self.build()
        result = json.loads((output / "data/curriculum.json").read_bytes())
        self.assertEqual(result["entries"], self.curriculum["entries"])
        self.assertEqual(result["counts"], self.curriculum["counts"])
        self.assertEqual(result["edition_id"], self.curriculum["edition_id"])
        for name in ("media/item.wav", "downloads/universal-skandinavian-learner.apkg",
                     "downloads/universal-skandinavian-learner.tsv"):
            self.assertEqual((output / name).read_bytes(), self.fixtures[name])
        self.assertEqual((output / "downloads/skandisk-learner.apkg").read_bytes(), b"branded-old-package")
        self.assertEqual(result["downloads"]["apkg"], "./downloads/skandisk-learner.apkg")
        self.assertEqual(result["downloads"]["manifest"], "./downloads/skandisk-package-manifest.json")
        self.assertIn("uscan-historical-v1-learning-v1", (output / "app.js").read_text())
        self.assertEqual(before, {p.relative_to(self.source).as_posix(): p.read_bytes()
                                 for p in self.source.rglob("*") if p.is_file()})
        self.assertTrue(presentation.audit(output, source_site=self.source, anki_transform=self.fake_anki)["passed"])
        self.assertEqual(manifest["inputs"]["source_manifest_sha256"],
                         presentation.sha(before["site-manifest.json"]))
        downloads = json.loads((output / "downloads/skandisk-package-manifest.json").read_bytes())
        for name, record in downloads["packages"].items():
            self.assertEqual(record["sha256"], presentation.sha((output / name).read_bytes()))
            self.assertEqual(record["source_sha256"], presentation.sha(before[record["source_path"]]))

    def test_metadata_supports_pages_base_path_without_changing_navigation(self):
        output, manifest = self.build(canonical_url="https://example.github.io/skandisk")
        parsed = Links()
        parsed.feed((output / "index.html").read_text())
        self.assertEqual([x["href"] for x in parsed.links if x.get("rel") == "canonical"],
                         ["https://example.github.io/skandisk/"])
        self.assertEqual([x["content"] for x in parsed.meta if x.get("property") == "og:url"],
                         ["https://example.github.io/skandisk/"])
        self.assertEqual([x["href"] for x in parsed.links if x.get("class") == "brand"], ["#start"])
        self.assertEqual([x["href"] for x in parsed.links if x.get("rel") == "icon"], ["./skandisk-icon.svg"])
        self.assertEqual([(x["src"], x["alt"]) for x in parsed.images if x.get("class") == "brand-emblem"],
                         [("./skandisk-icon.svg", "")])
        self.assertEqual((output / "skandisk-icon.svg").read_bytes(), presentation.EMBLEM.read_bytes())
        self.assertIn({"href": "./downloads/skandisk-learner.tsv"}, parsed.links)
        self.assertEqual(manifest["identity"]["canonical_url"], "https://example.github.io/skandisk/")
        self.assertIn("https://example.github.io/skandisk/sitemap.xml", (output / "robots.txt").read_text())

    def test_context_manifest_implicit_head_and_nested_icon_are_supported(self):
        self.fixtures["development.html"] = b'<!doctype html><html lang="en"><meta charset="utf-8"><title>Development contexts</title><body><main>ni</main></body></html>'
        self.fixtures["extra/reference.html"] = b'<html><head><title>Reference</title></head><body>hus</body></html>'
        for name in ("development.html", "extra/reference.html"):
            presentation._write(self.source, name, self.fixtures[name])
        self.write_manifest(schema="uscan_context_preview_site_manifest_0_1")
        manifest = json.loads((self.source / "site-manifest.json").read_bytes())
        del manifest["counts"]
        (self.source / "site-manifest.json").write_bytes(presentation.json_bytes(manifest))
        output, _ = self.build()
        parsed = Links()
        parsed.feed((output / "development.html").read_text())
        self.assertEqual([x["href"] for x in parsed.links if x.get("rel") == "canonical"],
                         ["https://skandisk.org/development.html"])
        parsed = Links()
        parsed.feed((output / "extra/reference.html").read_text())
        self.assertEqual([x["href"] for x in parsed.links if x.get("rel") == "icon"], ["../skandisk-icon.svg"])

    def test_share_previews_distinguish_pages_and_locales(self):
        source = presentation.ROOT / "learner-site"
        for name in ("locales/catalog.json", "lessons-0.2.json",
                     "locales/lessons/machine-recommended-0.2/sv.json", "translation.html"):
            self.fixtures[name] = (source / name).read_bytes()
            presentation._write(self.source, name, self.fixtures[name])
        self.write_manifest()
        output, manifest = self.build(canonical_url="https://example.github.io/skandisk")
        base = "https://example.github.io/skandisk/"
        cases = {
            "index.sv.html": ("Lär dig Skandisk", "sv_SE"),
            "translation.da.html": ("Oversæt til Skandisk", "da_DK"),
            "words.nb.html": ("Ordliste · Skandisk", "nb_NO"),
            "learn-first-words.sv.html": ("Börja med personer · Skandisk", "sv_SE"),
        }
        for path, (title, locale) in cases.items():
            with self.subTest(path=path):
                parser = Links()
                parser.feed((output / path).read_text("utf-8"))
                properties = {row["property"]: row["content"] for row in parser.meta if "property" in row}
                names = {row["name"]: row["content"] for row in parser.meta if "name" in row}
                self.assertEqual(properties["og:title"], title)
                self.assertEqual(properties["og:locale"], locale)
                self.assertEqual(properties["og:url"], base + path)
                self.assertEqual(properties["og:image"], base + presentation.SHARE_IMAGE.name)
                self.assertEqual(names["twitter:card"], "summary_large_image")
                self.assertEqual(names["twitter:description"], properties["og:description"])
                self.assertEqual(names["description"], properties["og:description"])
                self.assertIn({"rel": "canonical", "href": base + path}, parser.links)
                self.assertEqual({row["hreflang"] for row in parser.links if row.get("rel") == "alternate"},
                                 {"en", "sv", "da", "nb", "x-skandisk", "x-default"})
                self.assertIn(path, manifest["files"])
        self.assertEqual((output / presentation.SHARE_IMAGE.name).read_bytes(), presentation.SHARE_IMAGE.read_bytes())
        self.assertIn(base + "learn-first-words.sv.html", (output / "sitemap.xml").read_text())

    def test_historical_preview_download_fallback_is_explicit_and_branded(self):
        del self.curriculum["downloads"]
        for extension in ("apkg", "tsv"):
            old = "downloads/universal-skandinavian-learner." + extension
            new = "downloads/universal-skandinavian-preview." + extension
            self.fixtures[new] = self.fixtures.pop(old)
            (self.source / old).rename(self.source / new)
        self.fixtures["data/curriculum.json"] = presentation.json_bytes(self.curriculum)
        (self.source / "data/curriculum.json").write_bytes(self.fixtures["data/curriculum.json"])
        self.fixtures["app.js"] = self.fixtures["app.js"].replace(b"universal-skandinavian-learner", b"universal-skandinavian-preview")
        (self.source / "app.js").write_bytes(self.fixtures["app.js"])
        self.write_manifest(schema="uscan_learner_site_preview_0_1")
        output, _ = self.build()
        curriculum = json.loads((output / "data/curriculum.json").read_bytes())
        self.assertEqual(curriculum["downloads"]["apkg"], "./downloads/skandisk-preview.apkg")
        self.assertEqual(curriculum["downloads"]["manifest"], "./downloads/skandisk-package-manifest.json")
        self.assertEqual(curriculum["entries"], self.curriculum["entries"])

    def test_successor_download_roles_keep_exact_bytes_and_paths(self):
        roles = {
            "fresh_apkg": "downloads/successor/successor-fresh.apkg",
            "upgrade_apkg": "downloads/successor/successor-upgrade.apkg",
            "frequency_preview_upgrade_apkg": "downloads/successor/successor-upgrade-prior-preview.apkg",
            "tsv": "downloads/successor/successor.tsv",
            "readme": "downloads/successor/README.txt",
            "attribution": "downloads/successor/SOURCE_ATTRIBUTION.md",
        }
        for name in roles.values():
            self.fixtures[name] = ("exact reviewed artifact: " + name).encode()
            presentation._write(self.source, name, self.fixtures[name])
        self.curriculum["edition_status"] = "preview"
        self.curriculum["edition_binding"] = "successor"
        self.curriculum["downloads"] = {key: "./" + name for key, name in roles.items()}
        (self.source / "data/curriculum.json").write_bytes(presentation.json_bytes(self.curriculum))
        self.fixtures["data/curriculum.json"] = (self.source / "data/curriculum.json").read_bytes()
        self.write_manifest()

        output, manifest = self.build()
        package_manifest = json.loads((output / presentation.DOWNLOAD_MANIFEST).read_bytes())
        self.assertEqual(package_manifest["successor_download_roles"], roles)
        for name in roles.values():
            self.assertEqual((output / name).read_bytes(), self.fixtures[name])
            self.assertEqual(manifest["download_names"][name], name)
            self.assertEqual(package_manifest["packages"][name]["sha256"], presentation.sha(self.fixtures[name]))
        result = json.loads((output / "data/curriculum.json").read_bytes())
        self.assertEqual(result["edition_status"], "preview")
        self.assertEqual(result["edition_binding"], "successor")
        self.assertEqual(result["downloads"]["fresh_apkg"], "./downloads/successor/successor-fresh.apkg")
        self.assertEqual(result["downloads"]["upgrade_apkg"], "./downloads/successor/successor-upgrade.apkg")

    def test_translation_stage_preserves_provenance_catalog_and_runtime_bytes(self):
        retained = {
            "provenance/base-index.html": self.fixtures["index.html"],
            "provenance/base-site-manifest.json": (self.source / presentation.MANIFEST).read_bytes(),
            "locales/catalog.json": b'{"source_sha256":"hash-bound catalog; Universal Skandinavian is evidence"}\n',
            "localization.js": b"const STORAGE_KEY = 'uscan-ui-locale-v1';\n",
            "translation.js": b"const targetId = 'project';\n",
            "data/translation.json": b'{"target_id":"project","mappings":[]}\n',
        }
        self.fixtures.update(retained)
        self.fixtures["translation.html"] = b'<!doctype html><html data-i18n-title="page.title"><head><title>Translation workspace \xc2\xb7 Skandisk</title></head><body><header><a class="translation-brand" href="./index.html">Skandisk</a></header><main lang="x-skandisk"></main><script src="./localization.js"></script></body></html>'
        for name in (*retained, "translation.html"):
            presentation._write(self.source, name, self.fixtures[name])
        self.write_manifest(schema="uscan_translation_site_0_1")
        output, _ = self.build()
        for name, data in retained.items():
            self.assertEqual((output / name).read_bytes(), data, name)
        public = (output / "translation.html").read_text("utf-8")
        self.assertIn('href="https://skandisk.org/translation.html"', public)
        self.assertIn('data-i18n-title="page.title"', public)
        self.assertIn('lang="x-skandisk"', public)
        self.assertTrue(presentation.audit(output, source_site=self.source, anki_transform=self.fake_anki)["passed"])

        # A re-signed output manifest cannot bless changed upstream evidence or
        # a changed locale catalog whose source-text hashes have independent meaning.
        for name in ("provenance/base-index.html", "locales/catalog.json"):
            with self.subTest(name=name):
                target = output / name
                target.write_bytes(retained[name] + b"changed")
                manifest = json.loads((output / presentation.MANIFEST).read_bytes())
                manifest["files"][name] = presentation.sha(target.read_bytes())
                (output / presentation.MANIFEST).write_bytes(presentation.json_bytes(manifest))
                with self.assertRaisesRegex(ValueError, "changed preserved source file"):
                    presentation.audit(output, source_site=self.source, anki_transform=self.fake_anki)
                target.write_bytes(retained[name])
                manifest["files"][name] = presentation.sha(retained[name])
                (output / presentation.MANIFEST).write_bytes(presentation.json_bytes(manifest))

    def test_deterministic_build_and_archive(self):
        first, manifest1 = self.build("first")
        second, manifest2 = self.build("second")
        self.assertEqual(manifest1, manifest2)
        archive1, archive2 = self.root / "one.zip", self.root / "two.zip"
        presentation.archive_site(first, archive1)
        presentation.archive_site(second, archive2)
        self.assertEqual(archive1.read_bytes(), archive2.read_bytes())
        with zipfile.ZipFile(archive1) as archive:
            self.assertEqual(set(archive.namelist()), set(manifest1["files"]) | {"site-manifest.json"})
            for name, checksum in manifest1["files"].items():
                self.assertEqual(presentation.sha(archive.read(name)), checksum)

    def test_tampered_source_or_extra_file_is_rejected_before_output(self):
        (self.source / "media/item.wav").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.build()
        self.assertFalse((self.root / "output").exists())
        (self.source / "media/item.wav").write_bytes(self.fixtures["media/item.wav"])
        (self.source / "unlisted.txt").write_text("extra")
        with self.assertRaisesRegex(ValueError, "closure mismatch"):
            self.build()

    def test_traversal_duplicate_manifest_key_and_symlink_are_rejected(self):
        self.write_manifest(files={"../outside": "0" * 64})
        with self.assertRaisesRegex(ValueError, "unsafe manifest path"):
            self.build()
        (self.source / "site-manifest.json").write_text('{"schema":"one","schema":"two"}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            self.build()
        self.write_manifest()
        (self.source / "linked").symlink_to(self.source / "media/item.wav")
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.build()

    def test_overlapping_output_and_colliding_new_download_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "overlap"):
            presentation.build(self.source, self.source / "new", identity_path=self.identity_path)
        self.fixtures["downloads/skandisk-learner.apkg"] = b"unexpected-existing-name"
        presentation._write(self.source, "downloads/skandisk-learner.apkg", b"unexpected-existing-name")
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "collision"):
            self.build()
        self.assertFalse((self.root / "output").exists())

    def test_unsupported_escaping_seam_fails_before_output(self):
        self.fixtures["app.js"] = b"const unrelated = true;"
        (self.source / "app.js").write_bytes(self.fixtures["app.js"])
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "escaping seam"):
            self.build()
        self.assertFalse((self.root / "output").exists())

    def test_output_audit_rejects_resigned_entry_change_and_media_change(self):
        output, _ = self.build()
        curriculum = json.loads((output / "data/curriculum.json").read_bytes())
        curriculum["entries"][0]["form"] = "not-the-original"
        (output / "data/curriculum.json").write_bytes(presentation.json_bytes(curriculum))
        manifest = json.loads((output / "site-manifest.json").read_bytes())
        manifest["files"]["data/curriculum.json"] = presentation.sha((output / "data/curriculum.json").read_bytes())
        (output / "site-manifest.json").write_bytes(presentation.json_bytes(manifest))
        with self.assertRaisesRegex(ValueError, "changed learner entries"):
            presentation.audit(output, source_site=self.source, anki_transform=self.fake_anki)

    def test_rehashed_branded_apkg_and_resigned_nested_manifest_are_rejected(self):
        output, _ = self.build()
        target = output / "downloads/skandisk-learner.apkg"
        target.write_bytes(b"not an Anki package")
        nested_path = output / presentation.DOWNLOAD_MANIFEST
        nested = json.loads(nested_path.read_bytes())
        nested["packages"]["downloads/skandisk-learner.apkg"]["sha256"] = presentation.sha(target.read_bytes())
        nested["packages"]["downloads/skandisk-learner.apkg"]["bytes"] = target.stat().st_size
        nested_path.write_bytes(presentation.json_bytes(nested))
        manifest = json.loads((output / "site-manifest.json").read_bytes())
        for name in ("downloads/skandisk-learner.apkg", presentation.DOWNLOAD_MANIFEST):
            manifest["files"][name] = presentation.sha((output / name).read_bytes())
        (output / "site-manifest.json").write_bytes(presentation.json_bytes(manifest))
        with self.assertRaisesRegex(ValueError, "protected source transformation"):
            presentation.audit(output, source_site=self.source, anki_transform=self.fake_anki)

    def test_unsafe_display_identity_fails_before_output(self):
        self.identity["name"] = "Bad' <script>"
        self.identity_path.write_bytes(presentation.json_bytes(self.identity))
        with self.assertRaisesRegex(ValueError, "only letters"):
            self.build()
        self.assertFalse((self.root / "output").exists())

    def test_local_canonical_and_unsafe_urls(self):
        self.assertEqual(presentation.canonical_url("http://127.0.0.1:8765/preview"),
                         "http://127.0.0.1:8765/preview/")
        for value in ("http://skandisk.org", "https://skandisk.org/../bad", "https://skandisk.org/%2e%2e/bad",
                      "https://someone:secret@skandisk.org/", "https://skandisk.org/?x=1", "javascript:alert(1)"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                presentation.canonical_url(value)

    def test_asset_version_rewrites_local_scripts_and_styles_only_when_declared(self):
        # Pages without data-asset-version remain unversioned (preserving legacy templates/evidence).
        legacy_html = (
            '<!doctype html><html lang="en"><head>'
            '<link rel="stylesheet" href="./styles.css">'
            '<script src="./app.js" defer></script>'
            '<title>Skandisk</title></head><body><a class="brand" href="#start"><span>Old</span></a></body></html>'
        )
        legacy_out = presentation._html(legacy_html, self.identity, self.identity["canonical_url"], {}, main=True)
        self.assertIn('href="./styles.css"', legacy_out)
        self.assertIn('src="./app.js"', legacy_out)
        self.assertNotIn("?v=", legacy_out)

        # Build a presentation with data-asset-version on index/dictionary/translation + share locales + provenance/.
        self.fixtures["index.html"] = (
            b'<!doctype html><html lang="en" data-asset-version="v2-fa73cad"><head>'
            b'<link rel="stylesheet" href="./styles.css">'
            b'<script src="./localization.js" defer></script>'
            b'<script src="./app.js" defer></script>'
            b'<title>Universal Skandinavian</title></head>'
            b'<body><header><a class="brand" href="#start" aria-label="Universal Skandinavian home"><span>Old</span></a></header>'
            b'<main></main><noscript><a href="./downloads/universal-skandinavian-preview.tsv">TSV</a></noscript></body></html>'
        )
        self.fixtures["dictionary.html"] = (
            b'<!doctype html><html lang="en" data-asset-version="v2-fa73cad"><head>'
            b'<link rel="stylesheet" href="./styles.css">'
            b'<link rel="stylesheet" href="./v2-dictionary.css">'
            b'<script src="./localization.js" defer></script>'
            b'<script src="./v2-dictionary.js" defer></script>'
            b'<title>v2 Dictionary</title></head><body><main></main></body></html>'
        )
        self.fixtures["translation.html"] = (
            b'<!doctype html><html lang="en" data-asset-version="v2-fa73cad"><head>'
            b'<link rel="stylesheet" href="./styles.css">'
            b'<script src="./localization.js" defer></script>'
            b'<script type="module" src="./translation-beta.js"></script>'
            b'<title>Translate</title></head><body><main></main></body></html>'
        )
        self.fixtures["v2-dictionary.css"] = b"body{color:#111}"
        self.fixtures["v2-dictionary.js"] = b"console.log('v2');"
        self.fixtures["localization.js"] = b"console.log('loc');"
        self.fixtures["translation-beta.js"] = b"export const beta = true;"
        self.fixtures["provenance/archived.html"] = (
            b'<!doctype html><html lang="en" data-asset-version="v2-fa73cad"><head>'
            b'<link rel="stylesheet" href="./styles.css"><script src="./app.js"></script></head><body></body></html>'
        )
        share_keys = {k for pair in presentation.LEARNER_SHARE_COPY.values() for k in pair} | {
            "page.heading", "page.intro", "v2dict.heading", "v2dict.metaDescription", "learner.home.grammarIntro",
        }
        catalog_locales = {
            loc: {"messages": {k: {"text": f"{k} {loc}"} for k in share_keys}}
            for loc in ("en", "project", "sv", "da", "nb")
        }
        self.fixtures["locales/catalog.json"] = presentation.json_bytes({"locales": catalog_locales})
        for name, data in self.fixtures.items():
            presentation._write(self.source, name, data)
        self.write_manifest()

        output, _ = self.build(name="output-versioned")
        self.assertTrue(presentation.audit(output, source_site=self.source, anki_transform=self.fake_anki)["passed"])

        for page in ("index.html", "index.project.html", "index.sv.html", "index.da.html", "index.nb.html"):
            text = (output / page).read_text("utf-8")
            self.assertIn('href="./styles.css?v=v2-fa73cad"', text, page)
            self.assertIn('src="./localization.js?v=v2-fa73cad"', text, page)
            self.assertIn('src="./app.js?v=v2-fa73cad"', text, page)
        for page in ("dictionary.html", "dictionary.project.html", "dictionary.sv.html", "dictionary.da.html", "dictionary.nb.html"):
            text = (output / page).read_text("utf-8")
            self.assertIn('href="./styles.css?v=v2-fa73cad"', text, page)
            self.assertIn('href="./v2-dictionary.css?v=v2-fa73cad"', text, page)
            self.assertIn('src="./localization.js?v=v2-fa73cad"', text, page)
            self.assertIn('src="./v2-dictionary.js?v=v2-fa73cad"', text, page)
        for page in ("translation.html", "translation.project.html", "translation.sv.html", "translation.da.html", "translation.nb.html"):
            text = (output / page).read_text("utf-8")
            self.assertIn('href="./styles.css?v=v2-fa73cad"', text, page)
            self.assertIn('src="./localization.js?v=v2-fa73cad"', text, page)
            self.assertIn('src="./translation-beta.js?v=v2-fa73cad"', text, page)

        # Archived evidence under provenance/ stays verbatim and unrewritten.
        self.assertEqual((output / "provenance/archived.html").read_bytes(), self.fixtures["provenance/archived.html"])


if __name__ == "__main__":
    unittest.main()
