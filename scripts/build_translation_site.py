#!/usr/bin/env python3
"""Add the experimental translator and locale controls to an existing site build.

This packaging step copies an explicitly supplied site into a fresh output,
preserves its course data, and installs separately versioned machinery. It does
not publish a learner edition, replace a source producer, or deploy a website.
The base site must have been audited by its own producer when used for release.
"""
from __future__ import annotations

import argparse
import hashlib
from collections import Counter
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))
from uscan_translation_bundle_v11 import verify as verify_bundle
from lesson_pronunciation import INDEX_NAME as LESSON_PRONUNCIATION_INDEX
from lesson_pronunciation import SOURCE_PATH as LESSON_PRONUNCIATION_SOURCE
from lesson_pronunciation import validate_site as validate_lesson_pronunciation
from word_voice_comparison import package_word_voices
from phrase_voice_comparison import package_phrase_voices
from add_anki_voice_comparisons import library, additional_clips

SCHEMA = "uscan_translation_site_0_1"
MANIFEST = "site-manifest.json"
BASE_INDEX = "provenance/base-index.html"
BASE_MANIFEST = "provenance/base-site-manifest.json"
ENGLISH_VOCABULARY = "data/english-vocabulary.json"
SOURCE_FORM_COMPARISONS = "data/source-form-comparisons.json"
CORE_VOCABULARY = "implementation/learner_core_additions_v11_0_2.json"
ASSETS = (
    "translation.html", "translation.js", "v2-translator.js", "translation-ui.js", "translation.css",
    "localization.js", "locales/catalog.json", "data/translation.json", "data/v2-translation.json",
    "media/skandisk-emblem.svg",
    "translation-beta.js", "data/translation-beta-model.json",
    "data/translation-beta-model/model.intgemm.alphas.bin",
    "data/translation-beta-model/lex.s2t.bin", "data/translation-beta-model/vocab.spm",
    "bergamot/translator-worker.js", "bergamot/bergamot-translator-worker.js",
    "bergamot/bergamot-translator-worker.wasm", "bergamot/LICENSE.txt", "bergamot/SOURCE.txt",
)
NAVIGATION = {
    "#start": "nav.overview", "#learn": "nav.grammar", "#words": "nav.words",
    "#pronunciation": "nav.pronunciation", "#downloads": "nav.downloads",
    "#about": "nav.about",
}
CAPABILITIES = {
    "source_languages": ["sv", "da", "nb"], "target_id": "project",
    "word_lookup_languages": ["sv", "da", "nb", "en"],
    "html_target_tag": "x-skandisk", "ui_locales": ["en", "sv", "da", "nb", "project"],
    "translation_modes": ["lexical", "controlled"], "whole_sentence_abstention": True,
    "general_sentence_translation": False, "full_site_content_localized": False,
    "stores_submitted_text": False, "external_translation_requests": False,
}
MANIFEST_CLOSURE = {"excluded": [MANIFEST], "base": "site-root"}
CONTROLS = """
<section class="locale-bar" aria-label="Interface language" data-i18n-aria-label="locale.label">
  <label><span data-i18n="locale.label">Interface language</span>
    <select data-locale-selector aria-label="Interface language" data-i18n-aria-label="locale.label"></select>
  </label>
  <p data-localization-status role="status"></p>
  <p data-legacy-fallback lang="en">Definitions and source notes are in English.</p>
  <p data-locale-warning role="status" hidden></p>
</section>
"""


class BuildError(ValueError):
    pass


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encoded(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def files_at(directory: Path) -> dict[str, str]:
    files = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            raise BuildError(f"site trees must contain regular files, not symlinks: {path}")
        if path.is_file():
            files[path.relative_to(directory).as_posix()] = sha(path.read_bytes())
    return files


def english_vocabulary(curriculum: dict, root: Path) -> bytes:
    """Project the current learner glossary without modifying its source records."""
    core = json.loads((root / CORE_VOCABULARY).read_bytes())
    entries = {}
    for source in (curriculum, core):
        for entry in source.get("entries", []):
            if (entry.get("text_preview_eligible") is False
                    or "unresolved" in entry.get("english_status", "").lower()
                    or not all(entry.get(key) for key in ("candidate_id", "form", "pos", "english_gloss"))):
                continue
            entries.setdefault(entry["candidate_id"], {
                key: entry[key] for key in ("candidate_id", "form", "pos", "english_gloss")
            })
    return encoded({"entries": list(entries.values())})


def source_form_comparisons(curriculum: dict, mappings: list[dict]) -> bytes:
    """Project curated citation forms only when their selected senses match."""
    approved = {
        "usl02_core_sleep": ("sove", {"da": {"sove"}, "nb": {"sove"}, "sv": {"sova"}}),
        "usc4_c777781d9464af5ab883": ("bil", {"da": {"bil"}, "nb": {"bil"}, "sv": {"bil"}}),
        "usc11_589733b980b64cdb87725ad9": ("bror", {"da": {"bror"}, "nb": {"bror"}, "sv": {"bror"}}),
        "usc11_e2964aa6cf8cb17eca19e7a3": ("krig", {"da": {"krig"}, "nb": {"krig"}, "sv": {"krig"}}),
        "usc12_812fa40a6ac3aca4abb535af": ("fan", {"da": {"fan"}, "nb": {"fan"}, "sv": {"fan"}}),
        "usc12_5d312c95a578fbd6a2fc185e": ("dansk", {"da": {"dansk"}, "nb": {"dansk"}, "sv": {"dansk"}}),
        "usc12_90daad487ebe2cda6ad4c220": ("norsk", {"da": {"norsk"}, "nb": {"norsk"}, "sv": {"norsk"}}),
    }
    edition_id = curriculum.get("edition_id")
    packet = {"schema": "skandisk_source_form_comparisons_v1", "edition_id": edition_id, "entries": []}
    if curriculum.get("edition_binding") != "successor" or not edition_id:
        return encoded(packet)
    candidates = {row.get("candidate_id"): row for row in curriculum.get("entries", [])}
    for candidate_id, (target, source_forms) in approved.items():
        candidate = candidates.get(candidate_id)
        if not candidate or candidate.get("form") != target:
            continue
        selected_senses = set()
        for ref in candidate.get("evidence_refs", []):
            if ref.get("relation") != "selected" and ref.get("selected") is not True:
                continue
            language = "nb" if ref.get("country") in {"no", "nb"} else ref.get("country")
            sense = ref.get("source_sense_id") or ref.get("sense_id")
            if language in {"da", "nb", "sv"} and sense:
                selected_senses.add((language, sense))
        for language, forms in sorted(source_forms.items()):
            for form in sorted(forms):
                witness_ids = sorted({mapping["id"] for mapping in mappings
                                      if mapping.get("kind") == "lexical_candidate"
                                      and mapping.get("candidate_id") == candidate_id
                                      and mapping.get("source_language") == language
                                      and mapping.get("source_text") == form
                                      and mapping.get("target_text") == target
                                      and mapping.get("source_slot") == mapping.get("target_slot") == "citation"
                                      and any((language, ref.get("source_sense_id")) in selected_senses
                                              for ref in mapping.get("source_refs", []))
                                      and mapping.get("id")})
                if witness_ids:
                    packet["entries"].append({"candidate_id": candidate_id, "target_form": target, "language": language,
                                              "form": form, "slot": "citation", "witness_ids": witness_ids})
    return encoded(packet)


class InstallShell(HTMLParser):
    """Attach stable hooks while preserving existing app script and route bytes."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self.navigation_depth = 0
        self.navigation_count = 0
        self.header_count = 0
        self.head_count = 0
        self.app_count = 0
        self.localization_count = 0
        self.has_localization = False
        self.has_locale_selector = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "nav":
            self.navigation_depth += 1
        if tag == "script" and values.get("src") == "./app.js":
            self.app_count += 1
            if not self.has_localization:
                self.parts.append('<script src="./localization.js" defer></script>\n  ')
        if tag == "script" and values.get("src") == "./localization.js":
            self.localization_count += 1
        if "data-locale-selector" in values:
            self.has_locale_selector = True
        updates = {}
        if tag == "a" and values.get("href") in NAVIGATION:
            if self.navigation_depth or values.get("href") == "#about":
                updates["data-i18n"] = NAVIGATION[values["href"]]
        if tag in {"main", "dialog"}:
            updates["lang"] = "en"
        if not updates:
            self.parts.append(self.get_starttag_text())
            return
        combined = {**values, **updates}
        self.parts.append("<" + tag + "".join(
            " " + name + ("" if value is None else '="' + escape(value, quote=True) + '"')
            for name, value in combined.items()) + ">")

    def handle_startendtag(self, tag, attrs):
        self.parts.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if tag == "head":
            self.head_count += 1
            self.parts.append('<link rel="stylesheet" href="./translation.css">\n')
        if tag == "nav" and self.navigation_depth:
            self.navigation_count += 1
            self.parts.append('<a href="./translation.html" data-locale-href="./translation.html" '
                              'data-i18n="nav.translate">Translate</a>')
            self.navigation_depth -= 1
        self.parts.append("</" + tag + ">")
        if tag == "header" and not self.has_locale_selector:
            self.header_count += 1
            self.parts.append(CONTROLS)
        elif tag == "header":
            self.header_count += 1

    def handle_data(self, data):
        self.parts.append(data)

    def handle_entityref(self, name):
        self.parts.append("&" + name + ";")

    def handle_charref(self, name):
        self.parts.append("&#" + name + ";")

    def handle_comment(self, data):
        self.parts.append("<!--" + data + "-->")

    def handle_decl(self, decl):
        self.parts.append("<!" + decl + ">")


def install_shell(original: str) -> str:
    parser = InstallShell()
    parser.has_localization = 'src="./localization.js"' in original
    parser.has_locale_selector = "data-locale-selector" in original
    parser.feed(original)
    parser.close()
    if (parser.head_count, parser.header_count, parser.navigation_count, parser.app_count) != (1, 1, 1, 1):
        raise BuildError("expected one head, header, navigation and existing app script in the base site")
    if parser.localization_count > 1:
        raise BuildError("base site has duplicate localization scripts")
    return "".join(parser.parts)


def source_check(root: Path = ROOT) -> dict:
    """Run the actual shared validators, including catalog source-text hashes."""
    bundle = verify_bundle(root / "learner-site/data/translation.json", root)
    catalog = json.loads((root / "learner-site/locales/catalog.json").read_bytes())
    for key, entry in catalog["locales"]["en"]["messages"].items():
        if sha(entry["text"].encode("utf-8")) != entry["source_sha256"]:
            raise BuildError(f"catalog English source hash differs for {key}")
    script = """
const fs = require('node:fs');
const t = require('./learner-site/translation.js');
const l = require('./learner-site/localization.js');
const bundle = t.validateBundle(JSON.parse(fs.readFileSync('learner-site/data/translation.json','utf8')));
const c = JSON.parse(fs.readFileSync('learner-site/locales/catalog.json','utf8'));
l.validateCatalog(c);
const clauses = bundle.controlled_clauses;
if (!clauses) throw new Error('The installed sentence interface requires its explicit clause contract.');
const languages = Object.fromEntries(t.LANGUAGES.map(language => [language,
  [...new Set(clauses.predicates.filter(row => row.source_language === language)
    .map(row => row.source_slot))].sort()]));
console.log(JSON.stringify({
  locale_coverage: Object.fromEntries(l.locales.map(id=>[id,l.coverage(c,id)])),
  controlled_clause_scope: {
    schema: clauses.schema, evidence_class: clauses.evidence_class,
    patterns: clauses.patterns, predicates: [...new Set(clauses.predicates.map(row=>row.candidate_id))].sort(),
    finite_slots_by_language: languages, grammar_input_refs: clauses.grammar_input_refs,
    predicate_bindings: clauses.predicates.length,
    temporal_mapping_ids: [...new Set(clauses.predicates.flatMap(row=>row.temporal_mapping_ids))].sort(),
  },
}));
"""
    result = subprocess.run(["node", "-e", script], cwd=root, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise BuildError("shared browser asset validation failed: " + result.stderr.strip())
    return {"translation_counts": bundle["counts"], "translation_input_hashes": bundle["input_hashes"],
            **json.loads(result.stdout)}


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def validate_piper_project_samples(root: Path, successor_curriculum: Path | None,
                                  audio_mapping: Path | None) -> dict | None:
    """Bind active project samples to their exact 0.4 proposals and WAV hashes."""
    if audio_mapping is None:
        return None
    if successor_curriculum is None:
        raise BuildError("versioned pronunciation audio requires the exact successor curriculum")
    mapping = json.loads(audio_mapping.read_bytes())
    curriculum = json.loads(successor_curriculum.read_bytes())
    samples = json.loads((root / "learner-site/data/pronunciation.json").read_bytes()).get("examples", [])
    candidates = {row.get("candidate_id"): row for row in curriculum.get("entries", [])}
    by_source = {row.get("source_filename"): row for row in mapping.get("entries", [])}
    project = [row for row in samples if row.get("scope") == "project_candidate"]
    references = [row for row in samples if row.get("scope") == "native_reference_control"]
    if len(project) != 10 or len(references) != 12:
        raise BuildError("the live pronunciation page must retain ten project samples and twelve source-language controls")
    if Counter(row.get("language") for row in references) != Counter({"sv": 4, "da": 4, "no": 4}):
        raise BuildError("native reference controls must remain four each for Swedish, Danish, and Norwegian")
    site = root / "learner-site"
    legacy_path = site / "downloads/native-reference-manifest.json"
    legacy = json.loads(legacy_path.read_bytes())
    reference_manifest = json.loads((site / "downloads/piper-reference-manifest.json").read_bytes())
    if (reference_manifest.get("schema") != "skandisk_piper_reference_audio_v1"
            or reference_manifest.get("source_manifest_sha256") != sha_file(legacy_path)
            or reference_manifest.get("engine") != "Piper 1.8.0"):
        raise BuildError("Piper reference audio does not bind the original comparison list")
    piper_clips = {(clip["language"], clip["text"]): clip for clip in reference_manifest["clips"]}
    original = {(clip["language"], clip["text"]): clip for clip in legacy["records"]}
    expected = {(sample["language"], sample["form"]) for sample in references}
    if (expected != original.keys() or len(expected) != 12
            or piper_clips.keys() != expected
            or len(reference_manifest["clips"]) != 12):
        raise BuildError("Source-language comparison audio coverage differs")
    for sample in references:
        key = (sample["language"], sample["form"])
        clip = piper_clips[key]
        filename = clip["file"]
        digest = clip["sha256"]
        target = site / "media" / filename
        if (Path(filename).name != filename or sample["audio_url"] != "./media/" + filename
                or target.is_symlink() or not target.is_file() or sha_file(target) != digest):
            raise BuildError("Source-language audio differs from its pronunciation manifest")
    for sample in project:
        candidate = candidates.get(sample.get("candidate_id"))
        if (candidate is None or candidate.get("form") != sample.get("form")
                or candidate.get("ipa_proposal") != sample.get("ipa_proposal")
                or candidate.get("pronunciation_status") != "synthetic_approximation_unverified"):
            raise BuildError("a live project pronunciation sample differs from its exact 0.4 IPA proposal")
        mapped = by_source.get(candidate.get("audio_filename"))
        audio_url = sample.get("audio_url")
        if mapped is None or not isinstance(audio_url, str) or not audio_url.startswith("./media/"):
            raise BuildError("a live project pronunciation sample has no versioned audio mapping")
        alias = audio_url.removeprefix("./media/")
        target = root / "learner-site/media" / alias
        if (Path(alias).name != alias or target.is_symlink() or not target.is_file()
                or sha_file(target) != mapped.get("sha256")
                or mapped.get("candidate_id") != sample.get("candidate_id")):
            raise BuildError("a live project pronunciation sample asset differs from its versioned IPA rendering")
    return {"verified_project_samples": len(project), "source_language_controls": len(references),
            "piper_source_language_controls": len(piper_clips),
            "media_mapping_sha256": sha_file(audio_mapping)}


def build(base_site: Path, output: Path, root: Path = ROOT, *, audio_apkg: Path | None = None,
          audio_mapping: Path | None = None, successor_curriculum: Path | None = None,
          successor_lineage: Path | None = None) -> dict:
    base_site, output, root = base_site.resolve(), output.resolve(), root.resolve()
    if not base_site.is_dir():
        raise BuildError("base site is unavailable")
    project_pronunciation_receipt = validate_piper_project_samples(root, successor_curriculum, audio_mapping)
    if output.exists() or output == base_site or base_site in output.parents:
        raise BuildError("output must be a fresh directory outside the base site")
    for name in ("index.html", "app.js", "styles.css", "data/curriculum.json"):
        if not (base_site / name).is_file():
            raise BuildError("base site is missing " + name)
    if (base_site / MANIFEST).is_file():
        if json.loads((base_site / MANIFEST).read_bytes()).get("schema") == SCHEMA:
            raise BuildError("use an unmodified base site, not an already packaged translation site")
    if any((base_site / path).exists() for path in (BASE_INDEX, BASE_MANIFEST, ENGLISH_VOCABULARY, SOURCE_FORM_COMPARISONS)):
        raise BuildError("base site conflicts with reserved source-provenance paths")
    checked = source_check(root)
    base_files = files_at(base_site)
    original = (base_site / "index.html").read_text("utf-8")
    installed = install_shell(original).encode("utf-8")
    base_curriculum = json.loads((base_site / "data/curriculum.json").read_bytes())
    curriculum = base_curriculum
    successor_raw = successor_lineage_raw = None
    if successor_curriculum is not None:
        successor_raw = successor_curriculum.read_bytes()
        curriculum = json.loads(successor_raw)
        if (curriculum.get("schema") != "uscan_successor_anki_curriculum_0_1"
                or curriculum.get("edition_binding") != "successor"
                or curriculum.get("edition_status") != "preview"):
            raise BuildError("successor curriculum must use the bound preview contract")
        if successor_lineage is None or curriculum.get("lineage_path") != "./data/lineage.json":
            raise BuildError("successor curriculum requires its projected lineage input")
        successor_lineage_raw = successor_lineage.read_bytes()
        lineage = json.loads(successor_lineage_raw)
        if (lineage.get("schema") != "uscan_public_learner_lineage_0_1"
                or lineage.get("counts") != {"historical_unresolved": 20, "ambiguous_relations": 1}
                or len(lineage.get("historical_unresolved", [])) != 20
                or len(lineage.get("ambiguous_lineage", [])) != 1):
            raise BuildError("successor lineage does not meet the public unresolved-link contract")
    elif successor_lineage is not None:
        raise BuildError("successor lineage requires a successor curriculum")
    source_files = {name: sha((root / "learner-site" / name).read_bytes()) for name in ASSETS}
    collisions = sorted(set(ASSETS) & set(base_files))
    # The source directory also contains the machinery during development. An
    # identical asset is harmless; a different asset is never silently replaced.
    for name in collisions:
        if base_files[name] != source_files[name]:
            raise BuildError("base has a conflicting translation asset: " + name)
    shutil.copytree(base_site, output)
    (output / "provenance").mkdir(exist_ok=True)
    shutil.copyfile(base_site / "index.html", output / BASE_INDEX)
    relocations = {"index.html": BASE_INDEX}
    if successor_raw is not None:
        shutil.copyfile(base_site / "data/curriculum.json", output / "provenance/base-curriculum.json")
        relocations["data/curriculum.json"] = "provenance/base-curriculum.json"
        (output / "data/curriculum.json").write_bytes(successor_raw)
        (output / "data/lineage.json").write_bytes(successor_lineage_raw)
    if (base_site / MANIFEST).is_file():
        (output / MANIFEST).rename(output / BASE_MANIFEST)
        relocations[MANIFEST] = BASE_MANIFEST
    for name in ASSETS:
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / "learner-site" / name, destination)
    (output / "index.html").write_bytes(installed)
    (output / ENGLISH_VOCABULARY).write_bytes(english_vocabulary(base_curriculum, root))
    mappings = json.loads((output / "data/translation.json").read_bytes())["mappings"]
    (output / SOURCE_FORM_COMPARISONS).write_bytes(source_form_comparisons(curriculum, mappings))
    word_voices = check_voice_comparisons(output, root, successor_curriculum, verify=False)
    audio_receipt = None
    if audio_apkg is not None:
        from extract_anki_audio import AudioBuildError, extract_anki_audio
        try:
            audio_result = extract_anki_audio(audio_apkg, output / "data/curriculum.json", output / "media", audio_mapping,
                                             additional_media=anki_comparison_media(root, successor_curriculum))
        except (AudioBuildError, OSError) as exc:
            raise BuildError("APKG audio extraction failed before site manifest creation: " + str(exc)) from exc
        audio_receipt = {"apkg_sha256": sha_file(audio_apkg), **audio_result}
    v2_audio_receipt = extract_v2_audio(output, verify_only=False)
    check_lesson_pronunciation(output, root, successor_curriculum)
    manifest = {
        "schema": SCHEMA, "producer": "scripts/build_translation_site.py",
        "producer_sha256": sha((root / "scripts/build_translation_site.py").read_bytes()),
        "base": {"edition": curriculum.get("edition"), "schema": curriculum.get("schema"),
                 "inventory_entries": len(curriculum.get("entries", [])),
                 "files": base_files, "relocations": relocations,
                 "previously_audited_by_this_step": False},
        "installed_assets": source_files, "files": files_at(output),
        "learner_audio": audio_receipt,
        "v2_audio": v2_audio_receipt,
        "word_voice_comparison": word_voices,
        "project_pronunciation": project_pronunciation_receipt,
        "successor_overlay": (None if successor_raw is None else {
            "curriculum_sha256": sha(successor_raw), "lineage_sha256": sha(successor_lineage_raw),
            "base_curriculum_path": "provenance/base-curriculum.json"}),
        "manifest_closure": MANIFEST_CLOSURE,
        "capabilities": CAPABILITIES,
        **checked,
    }
    (output / MANIFEST).write_bytes(encoded(manifest))
    return verify(output, root, audio_apkg=audio_apkg, audio_mapping=audio_mapping,
                  successor_curriculum=successor_curriculum, successor_lineage=successor_lineage)


def extract_v2_audio(output: Path, *, verify_only: bool) -> dict | None:
    """Extract and hash-verify Skandisk v2 MP3 clips from downloads/v2/skandisk-v2.apkg."""
    apkg = output / "downloads/v2/skandisk-v2.apkg"
    manifest_path = output / "downloads/v2/skandisk-v2-audio-manifest.json"
    if not apkg.is_file() and not manifest_path.is_file():
        return None
    if not apkg.is_file() or not manifest_path.is_file():
        raise BuildError("v2 audio requires both downloads/v2/skandisk-v2.apkg and skandisk-v2-audio-manifest.json")
    import zipfile
    audio_manifest = json.loads(manifest_path.read_bytes())
    if audio_manifest.get("schema") != "skandisk_v2_audio_manifest_v1":
        raise BuildError("unsupported v2 audio manifest schema")
    apkg_sha = sha_file(apkg)
    if audio_manifest.get("apkg", {}).get("apkg_sha256") != apkg_sha:
        raise BuildError("skandisk-v2.apkg hash differs from skandisk-v2-audio-manifest.json")
    expected = {row["file"]: row["sha256"] for row in audio_manifest.get("entries", [])}
    media_dir = output / "media/v2"
    if verify_only:
        if not media_dir.is_dir():
            raise BuildError("missing extracted media/v2 directory")
        actual = {p.name: sha_file(p) for p in media_dir.iterdir() if p.is_file()}
        if actual != expected:
            raise BuildError("extracted media/v2 MP3 closure differs from v2 audio manifest")
    else:
        media_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(apkg) as zf:
            media_map = json.loads(zf.read("media"))
            seen = set()
            for idx, fname in media_map.items():
                if Path(fname).name != fname or not fname.endswith(".mp3") or fname not in expected:
                    raise BuildError(f"unexpected v2 APKG media member: {fname}")
                payload = zf.read(idx)
                if sha(payload) != expected[fname]:
                    raise BuildError(f"v2 APKG audio hash mismatch for {fname}")
                (media_dir / fname).write_bytes(payload)
                seen.add(fname)
            if seen != set(expected):
                raise BuildError("v2 APKG audio extraction is incomplete")
    return {
        "apkg_sha256": apkg_sha,
        "manifest_sha256": sha_file(manifest_path),
        "clips": len(expected),
    }


def check_lesson_pronunciation(output: Path, root: Path,
                               successor_curriculum: Path | None) -> None:
    index = output / LESSON_PRONUNCIATION_INDEX
    published_curriculum = (successor_curriculum is not None
                            and successor_curriculum.name == Path(LESSON_PRONUNCIATION_SOURCE).name)
    if published_curriculum:
        source = root / "learner-site" / LESSON_PRONUNCIATION_INDEX
        if not index.is_file() or not source.is_file() or index.read_bytes() != source.read_bytes():
            raise BuildError("packaged lesson pronunciation index differs from release source")
    if index.is_file():
        try:
            validate_lesson_pronunciation(output)
        except ValueError as exc:
            raise BuildError("lesson pronunciation index validation failed: " + str(exc)) from exc


def check_voice_comparisons(output: Path, root: Path, curriculum: Path | None, *, verify: bool) -> dict | None:
    if curriculum is None or curriculum.name != Path(LESSON_PRONUNCIATION_SOURCE).name:
        return None
    directory = root / "release-data/successor-preview"
    try:
        references = json.loads((root / "learner-site/downloads/piper-reference-manifest.json").read_bytes())
        raw = curriculum.read_bytes()
        lessons = (root / "learner-site/lessons-0.2.json").read_bytes()
        return {
            "words": package_word_voices(directory / "word-voices", raw, references["voices"], output, verify=verify),
            "phrases": package_phrase_voices(directory / "phrase-voices", lessons, raw, references["voices"], output, verify=verify),
        }
    except (OSError, ValueError, KeyError) as exc:
        raise BuildError(f"voice comparison validation failed: {exc}") from exc


def anki_comparison_media(root: Path, curriculum: Path | None) -> dict[str, str]:
    if curriculum is None or curriculum.name != Path(LESSON_PRONUNCIATION_SOURCE).name:
        return {}
    release = root / "release-data/successor-preview"
    words, _, phrases = library(release, curriculum.read_bytes())
    return {name: clip[2] for name, clip in additional_clips(words, phrases).items()}


def verify(output: Path, root: Path = ROOT, *, audio_apkg: Path | None = None,
           audio_mapping: Path | None = None, successor_curriculum: Path | None = None,
           successor_lineage: Path | None = None) -> dict:
    output = output.resolve()
    try:
        manifest = json.loads((output / MANIFEST).read_bytes())
    except (OSError, json.JSONDecodeError) as exc:
        raise BuildError("translation site manifest is missing or invalid") from exc
    if manifest.get("schema") != SCHEMA:
        raise BuildError("unsupported translation site manifest")
    check_lesson_pronunciation(output, root, successor_curriculum)
    if manifest.get("word_voice_comparison") != check_voice_comparisons(output, root, successor_curriculum, verify=True):
        raise BuildError("word voice comparison differs from its release receipt")
    if (manifest.get("producer") != "scripts/build_translation_site.py"
            or manifest.get("capabilities") != CAPABILITIES
            or manifest.get("manifest_closure") != MANIFEST_CLOSURE):
        raise BuildError("translation site producer or capability contract differs")
    actual = files_at(output)
    actual.pop(MANIFEST, None)
    if actual != manifest.get("files"):
        raise BuildError("translation site file closure or hashes differ")
    if manifest.get("producer_sha256") != sha((root / "scripts/build_translation_site.py").read_bytes()):
        raise BuildError("translation site producer differs; rebuild the development package")
    source_files = {name: sha((root / "learner-site" / name).read_bytes()) for name in ASSETS}
    if manifest.get("installed_assets") != source_files:
        raise BuildError("translation source assets differ; rebuild the development package")
    for name, expected in manifest["base"]["files"].items():
        location = manifest["base"]["relocations"].get(name, name)
        if actual.get(location) != expected:
            raise BuildError("packaging changed an existing course file: " + name)
    curriculum = json.loads((output / "data/curriculum.json").read_bytes())
    overlay = manifest.get("successor_overlay")
    if overlay is None:
        if successor_curriculum is not None or successor_lineage is not None:
            raise BuildError("site manifest does not bind successor overlay inputs")
        vocabulary_source = curriculum
    else:
        if not isinstance(overlay, dict) or successor_curriculum is None or successor_lineage is None:
            raise BuildError("verification requires the exact successor curriculum and lineage inputs")
        successor_raw = successor_curriculum.read_bytes()
        lineage_raw = successor_lineage.read_bytes()
        if (overlay.get("curriculum_sha256") != sha(successor_raw)
                or overlay.get("lineage_sha256") != sha(lineage_raw)
                or overlay.get("base_curriculum_path") != "provenance/base-curriculum.json"
                or (output / "data/curriculum.json").read_bytes() != successor_raw
                or (output / "data/lineage.json").read_bytes() != lineage_raw):
            raise BuildError("successor learner data differs from its hash-bound inputs")
        vocabulary_source = json.loads((output / overlay["base_curriculum_path"]).read_bytes())
    expected_base = {"edition": curriculum.get("edition"), "schema": curriculum.get("schema"),
                     "inventory_entries": len(curriculum.get("entries", [])),
                     "previously_audited_by_this_step": False}
    if any(manifest["base"].get(key) != value for key, value in expected_base.items()):
        raise BuildError("base site inventory or audit claims differ")
    if (output / ENGLISH_VOCABULARY).read_bytes() != english_vocabulary(vocabulary_source, root):
        raise BuildError("English vocabulary differs from its frozen source curriculum")
    mappings = json.loads((root / "learner-site/data/translation.json").read_bytes())["mappings"]
    if SOURCE_FORM_COMPARISONS not in actual or (output / SOURCE_FORM_COMPARISONS).read_bytes() != source_form_comparisons(curriculum, mappings):
        raise BuildError("source-form comparison projection differs from its validated inputs")
    audio_receipt = manifest.get("learner_audio")
    if manifest.get("v2_audio") != extract_v2_audio(output, verify_only=True):
        raise BuildError("v2 audio closure differs from site manifest")
    if manifest.get("project_pronunciation") != validate_piper_project_samples(root, successor_curriculum, audio_mapping):
        raise BuildError("live project pronunciation assets differ from their 0.4 IPA mapping")
    if audio_receipt is None:
        if audio_apkg is not None:
            raise BuildError("site manifest does not bind an APKG audio input")
    else:
        if not isinstance(audio_receipt, dict):
            raise BuildError("site manifest learner audio receipt is invalid")
        if audio_apkg is None:
            raise BuildError("verification requires the exact APKG audio input")
        if audio_receipt.get("apkg_sha256") != sha_file(audio_apkg):
            raise BuildError("APKG audio input hash differs from site manifest")
        from extract_anki_audio import AudioBuildError, extract_anki_audio
        try:
            audio_result = extract_anki_audio(audio_apkg, output / "data/curriculum.json", output / "media", audio_mapping,
                                             additional_media=anki_comparison_media(root, successor_curriculum))
        except (AudioBuildError, OSError) as exc:
            raise BuildError("site audio closure differs from its APKG: " + str(exc)) from exc
        for key in ("referenced_wav_files", "audio_bytes", "versioned_media_mapping_sha256"):
            if audio_receipt.get(key) != audio_result.get(key):
                raise BuildError("APKG audio file closure differs from site manifest")
        closed_after_audio = files_at(output)
        closed_after_audio.pop(MANIFEST, None)
        if closed_after_audio != manifest.get("files"):
            raise BuildError("site file closure changed while verifying APKG audio")
    expected_relocations = {"index.html": BASE_INDEX}
    if overlay is not None:
        expected_relocations["data/curriculum.json"] = "provenance/base-curriculum.json"
    if MANIFEST in manifest["base"]["files"]:
        expected_relocations[MANIFEST] = BASE_MANIFEST
    if manifest["base"]["relocations"] != expected_relocations:
        raise BuildError("base source receipt locations differ")
    replayed_index = install_shell((output / BASE_INDEX).read_text("utf-8")).encode("utf-8")
    if (output / "index.html").read_bytes() != replayed_index:
        raise BuildError("installed site shell differs from exact replay")
    for name, expected in source_files.items():
        if actual.get(name) != expected:
            raise BuildError("installed asset differs: " + name)
    checked = source_check(root)
    if any(manifest.get(key) != value for key, value in checked.items()):
        raise BuildError("translation source coverage or input bindings differ")
    return manifest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-site", type=Path, help="existing generated learner site")
    parser.add_argument("--audio-apkg", type=Path, help="fresh APKG whose exact curriculum WAVs are added before manifest creation")
    parser.add_argument("--audio-mapping", type=Path, help="pinned curriculum-to-versioned-media map for an audio refresh")
    parser.add_argument("--successor-curriculum", type=Path, help="reviewed public curriculum installed as the learner-facing data")
    parser.add_argument("--successor-lineage", type=Path, help="matching bounded public lineage projection")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--output", type=Path, help="fresh development output")
    action.add_argument("--verify", type=Path, help="verify a previously built development output")
    args = parser.parse_args(argv)
    try:
        if args.output and not args.base_site:
            parser.error("--base-site is required with --output")
        manifest = verify(args.verify, audio_apkg=args.audio_apkg, audio_mapping=args.audio_mapping,
                          successor_curriculum=args.successor_curriculum,
                          successor_lineage=args.successor_lineage) if args.verify else build(
            args.base_site, args.output, audio_apkg=args.audio_apkg, audio_mapping=args.audio_mapping,
            successor_curriculum=args.successor_curriculum,
            successor_lineage=args.successor_lineage)
    except (BuildError, OSError, ValueError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2
    print(json.dumps({"verified": True, "site_files": len(manifest["files"]),
                      "translation_counts": manifest["translation_counts"],
                      "locale_coverage": {key: {name: row[name] for name in ("available", "total", "fallback")}
                                          for key, row in manifest["locale_coverage"].items()}}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
