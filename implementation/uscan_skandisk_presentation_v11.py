#!/usr/bin/env python3
"""Build a branded presentation of a verified site without changing its replay inputs.

The upstream site, lexical records, identity namespaces and media remain evidence.
Only newly built presentation files and explicitly migrated Anki downloads change.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import html
import json
from pathlib import Path, PurePosixPath
import re
import tempfile
from urllib.parse import quote, unquote, urlsplit, urlunsplit
import zipfile


ROOT = Path(__file__).resolve().parents[1]
IDENTITY = ROOT / "implementation/project_identity.json"
EMBLEM = ROOT / "learner-site/media/skandisk-emblem.svg"
SHARE_IMAGE = ROOT / ".github/images/skandisk-share.png"
SCHEMA = "skandisk_site_presentation_v1"
SOURCE_SCHEMAS = {
    "uscan_learner_site_edition_0_2",
    "uscan_learner_site_preview_0_1",
    "uscan_context_preview_site_manifest_0_1",
    "uscan_translation_site_0_1",
    *(f"frequency_intent_learner_preview_site_manifest_v{i}" for i in range(1, 5)),
}
MANIFEST = "site-manifest.json"
UPSTREAM_MANIFEST = "provenance/upstream-site-manifest.json"
IDENTITY_INPUT = "provenance/project-identity.json"
DOWNLOAD_MANIFEST = "downloads/skandisk-package-manifest.json"
IMPORT_GUIDE = "downloads/skandisk-import-guide.txt"
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
SHARE_LOCALES = {
    "en": ("en", "en_US", "The Skandisk emblem and wordmark"),
    "sv": ("sv", "sv_SE", "Skandisks emblem och ordmärke"),
    "da": ("da", "da_DK", "Skandisks emblem og ordmærke"),
    "nb": ("nb", "nb_NO", "Skandisks emblem og ordmerke"),
    "project": ("x-skandisk", None, "Skandisk sitt emblem og ordmerke"),
}
LEARNER_SHARE_COPY = {
    "": ("learner.home.heading", "learner.home.intro"),
    "learn": ("learner.lesson.course", "learner.home.grammarIntro"),
    "words": ("learner.words.heading", "learner.words.intro"),
    "pronunciation": ("learner.sounds.heading", "learner.sounds.intro"),
    "downloads": ("learner.downloads.heading", "learner.downloads.intro"),
    "about": ("learner.about.heading", "learner.about.skandiskForms"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key: " + key)
        result[key] = value
    return result


def read_json(data: bytes):
    return json.loads(data, object_pairs_hook=_unique_object)


def safe_relative(name: str) -> str:
    require(isinstance(name, str) and name and "\\" not in name
            and not any(ord(c) < 32 for c in name), "unsafe manifest path")
    path = PurePosixPath(name)
    require(not path.is_absolute() and path.as_posix() == name
            and not any(part in {"", ".", ".."} for part in name.split("/")),
            "unsafe manifest path: " + name)
    return name


def _no_symlink_ancestors(path: Path):
    for part in (path, *path.parents):
        require(not part.is_symlink(), "symlink path is not accepted: " + str(part))


def _files(root: Path) -> dict[str, Path]:
    _no_symlink_ancestors(root)
    require(root.is_dir(), "site directory is missing")
    result = {}
    for path in sorted(root.rglob("*")):
        require(not path.is_symlink(), "site contains a symlink")
        require(path.is_dir() or path.is_file(), "site contains a non-regular file")
        if path.is_file():
            result[safe_relative(path.relative_to(root).as_posix())] = path
    return result


def verify_closed_site(root: Path, *, schemas: set[str]) -> tuple[dict, dict[str, Path]]:
    files = _files(root)
    require(MANIFEST in files, "site-manifest.json is required")
    document = read_json(files[MANIFEST].read_bytes())
    require(isinstance(document, dict) and document.get("schema") in schemas,
            "unsupported site manifest schema")
    expected = document.get("files")
    require(isinstance(expected, dict) and bool(expected), "site manifest has no file closure")
    for name, checksum in expected.items():
        safe_relative(name)
        require(name != MANIFEST and isinstance(checksum, str) and SHA256.fullmatch(checksum),
                "invalid site manifest hash")
    require(set(expected) == set(files) - {MANIFEST}, "site manifest file closure mismatch")
    for name, checksum in expected.items():
        require(sha(files[name].read_bytes()) == checksum, "site input hash mismatch: " + name)
    return document, files


def canonical_url(value: str) -> str:
    require(isinstance(value, str) and not any(c.isspace() for c in value), "invalid canonical URL")
    parts = urlsplit(value)
    require(parts.scheme in {"https", "http"} and parts.hostname
            and not parts.username and not parts.password
            and not parts.query and not parts.fragment, "invalid canonical URL")
    require(parts.scheme == "https" or parts.hostname in {"localhost", "127.0.0.1", "::1"},
            "public canonical URL must use HTTPS")
    require(not any(p in {".", ".."} for p in unquote(parts.path).split("/"))
            and "\\" not in unquote(parts.path), "unsafe canonical base path")
    # Validate the port and keep a Pages project path or local preview path.
    parts.port
    return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/") + "/", "", ""))


def load_identity(path: Path) -> tuple[dict, bytes]:
    _no_symlink_ancestors(path)
    raw = path.read_bytes()
    return _identity_document(raw), raw


def _identity_document(raw: bytes) -> dict:
    identity = read_json(raw)
    require(isinstance(identity, dict) and identity.get("schema") == "skandisk_project_identity_v1",
            "unsupported project identity")
    for key in ("name", "description", "repository_url", "download_prefix"):
        require(isinstance(identity.get(key), str) and identity[key].strip()
                and not any(ord(c) < 32 for c in identity[key]), "invalid identity field: " + key)
    require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", identity["download_prefix"]),
            "invalid download prefix")
    require(re.fullmatch(r"[^\W\d_]+(?:[ -][^\W\d_]+)*", identity["name"]),
            "display name must contain only letters, spaces or hyphens")
    require(re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?", identity["repository_url"]),
            "repository URL must name a GitHub repository")
    identity["canonical_url"] = canonical_url(identity.get("canonical_url"))
    aliases = identity.get("legacy_display_names")
    require(isinstance(aliases, list) and aliases
            and all(isinstance(x, str) and x and x != identity["name"] for x in aliases)
            and len(aliases) == len(set(aliases)),
            "invalid display-name migration")
    return identity


def _display(text: str, identity: dict) -> str:
    for old in identity["legacy_display_names"]:
        text = text.replace(old, identity["name"])
    return text


def _branded_path(name: str, identity: dict) -> str:
    path = PurePosixPath(name)
    basename = path.name
    prefix = identity["download_prefix"]
    for alias in identity["legacy_display_names"]:
        old_prefix = alias.lower().replace(" ", "-")
        if basename.startswith(old_prefix + "-"):
            return (path.parent / (prefix + basename[len(old_prefix):])).as_posix()
    if not basename.startswith(prefix + "-"):
        basename = prefix + "-" + basename
    return (path.parent / basename).as_posix()


def _rewrite_links(text: str, mapping: dict[str, str]) -> str:
    # One pass avoids replacing a legacy basename again inside its new alias.
    if not mapping:
        return text
    expression = re.compile("|".join(re.escape(k) for k in sorted(mapping, key=len, reverse=True)))
    return expression.sub(lambda match: mapping[match.group()], text)


def _share_path(page: str, locale: str, route: str = "") -> str:
    if page == "index" and not route and locale == "en":
        return ""
    suffix = "" if locale == "en" else "." + locale
    return (route.replace("/", "-") or page) + suffix + ".html"


def _share_variants(originals: dict[str, Path], curriculum: dict):
    catalog = originals.get("locales/catalog.json")
    if catalog is None:
        return
    locales = read_json(catalog.read_bytes()).get("locales", {})
    if not all(locale in locales for locale in SHARE_LOCALES):
        return
    lesson_path = curriculum.get("lessons_path", "./lessons-0.2.json").removeprefix("./")
    lesson_file = originals.get("lessons-v2.json") or originals.get(lesson_path) or originals.get("lessons.json")
    lesson_data = read_json(lesson_file.read_bytes()) if lesson_file else {}
    lessons = lesson_data if isinstance(lesson_data, list) else lesson_data.get("lessons", [])
    edition = lesson_data.get("edition") if isinstance(lesson_data, dict) else None
    lessons_by_route = {
        "learn/" + item["id"]: item for item in lessons
        if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", item["id"])
    }
    learner_routes = {**LEARNER_SHARE_COPY, **dict.fromkeys(lessons_by_route)}
    for locale in SHARE_LOCALES:
        messages = locales[locale]["messages"]
        prefix = (
            "skandisk-v2/" if edition == "skandisk-v2"
            else "machine-recommended-0.2/" if edition == "machine-recommended-0.2"
            else ""
        )
        lesson_locale_path = originals.get(f"locales/lessons/{prefix}{locale}.json")
        localized_lessons = read_json(lesson_locale_path.read_bytes()).get("lessons", {}) if lesson_locale_path else {}
        for route, keys in learner_routes.items():
            if keys is None:
                lesson = lessons_by_route[route]
                localized = localized_lessons.get(lesson["id"], {})
                title = localized.get("title") or lesson["title"]
                description = localized.get("summary") or (
                    lesson["summary"] if locale == "en" else messages["learner.home.grammarIntro"]["text"]
                )
            else:
                title, description = (messages[key]["text"] for key in keys)
            yield "index", locale, route, title, description, learner_routes
        if "translation.html" in originals:
            yield "translation", locale, "", messages["page.heading"]["text"], messages["page.intro"]["text"], {}
        if "dictionary.html" in originals and "v2dict.heading" in messages and "v2dict.metaDescription" in messages:
            yield "dictionary", locale, "", messages["v2dict.heading"]["text"], messages["v2dict.metaDescription"]["text"], {}


def _version_local_assets(source: str) -> str:
    """Append ?v=<data-asset-version> to local ./ script and stylesheet URLs when declared."""
    match = re.search(
        r'<html\b[^>]*\bdata-asset-version=["\']([^"\']+)["\']',
        source,
        re.IGNORECASE,
    )
    if not match:
        return source
    token = quote(match.group(1).strip(), safe="._-")
    if not token:
        return source

    def version_script(tag_match: re.Match[str]) -> str:
        tag = tag_match.group(0)
        return re.sub(
            r'(\bsrc=["\'])(\./[^"\'?#]+\.js)(["\'])',
            lambda m: f"{m.group(1)}{m.group(2)}?v={token}{m.group(3)}",
            tag,
            count=1,
            flags=re.IGNORECASE,
        )

    def version_stylesheet(tag_match: re.Match[str]) -> str:
        tag = tag_match.group(0)
        if not re.search(r'\brel=["\']stylesheet["\']', tag, re.IGNORECASE):
            return tag
        return re.sub(
            r'(\bhref=["\'])(\./[^"\'?#]+\.css)(["\'])',
            lambda m: f"{m.group(1)}{m.group(2)}?v={token}{m.group(3)}",
            tag,
            count=1,
            flags=re.IGNORECASE,
        )

    result = re.sub(r"<script\b[^>]*>", version_script, source, flags=re.IGNORECASE)
    result = re.sub(r"<link\b[^>]*>", version_stylesheet, result, flags=re.IGNORECASE)
    return result


def _html(source: str, identity: dict, url: str, mapping: dict[str, str], *, main: bool,
          icon_href: str = "./skandisk-icon.svg", share: dict | None = None) -> str:
    result = _version_local_assets(_rewrite_links(_display(source, identity), mapping))
    name = html.escape(identity["name"], quote=True)
    title_match = re.search(r"<title>(.*?)</title>", result, re.DOTALL | re.IGNORECASE)
    title = html.unescape(title_match[1].strip()) if title_match else identity["name"]
    if main:
        brand = (f'<a class="brand" href="#start" aria-label="{name} home" data-i18n-aria-label="learner.homeLink">'
                 f'<img class="brand-emblem" src="{html.escape(icon_href, quote=True)}" width="48" height="48" alt="">'
                 f'<span><strong>{name}</strong></span></a>')
        result, count = re.subn(r'<a\b[^>]*class=[\"\']brand[\"\'][^>]*>.*?</a>', brand,
                                result, flags=re.DOTALL | re.IGNORECASE)
        require(count == 1, "site brand seam changed")
    description = identity["description"]
    locale = "en"
    if share:
        title, description, locale = (share[key] for key in ("title", "description", "locale"))
        language = SHARE_LOCALES[locale][0]
        attributes = f' lang="{language}" data-share-page="{share["page"]}"'
        if share["routes"]:
            attributes += ' data-share-routes="' + " ".join(filter(None, share["routes"])) + '"'
        result = re.sub(r"<html\b([^>]*)>", lambda m: "<html" + re.sub(
            r'\s+lang=["\'][^"\']*["\']', "", m[1], flags=re.IGNORECASE) + attributes + ">",
            result, count=1, flags=re.IGNORECASE)
    elif main:
        title = f'{identity["name"]} · Learning guide'
    if identity["name"].casefold() not in title.casefold():
        title += " · " + identity["name"]
    title = html.escape(_display(title, identity), quote=True)
    description = html.escape(_display(description, identity), quote=True)
    if title_match:
        result = re.sub(r"<title>.*?</title>", lambda _: f"<title>{title}</title>",
                        result, count=1, flags=re.DOTALL | re.IGNORECASE)
    # Metadata is emitted once, including when a future upstream supplies it.
    def strip_meta(match):
        tag = match.group()
        controlled = re.search(r'\b(?:name|property)=[\"\'](?:description|application-name|og:[^\"\']+|twitter:[^\"\']+)[\"\']',
                               tag, re.IGNORECASE)
        return "" if controlled else tag
    result = re.sub(r"<meta\b[^>]*>", strip_meta, result, flags=re.IGNORECASE)
    result = re.sub(r'<link\b[^>]*rel=[\"\'](?:canonical|icon)[\"\'][^>]*>', "", result,
                    flags=re.IGNORECASE)
    escaped_url = html.escape(url, quote=True)
    image = html.escape(identity["canonical_url"] + SHARE_IMAGE.name, quote=True)
    _, og_locale, alt = SHARE_LOCALES[locale]
    alt = html.escape(alt.replace("Skandisk", identity["name"]), quote=True)
    metadata = (f'  <meta name="description" content="{description}">\n'
                f'  <meta name="application-name" content="{name}">\n'
                f'  <link rel="canonical" href="{escaped_url}">\n'
                f'  <link rel="icon" type="image/svg+xml" href="{html.escape(icon_href, quote=True)}">\n'
                f'  <meta property="og:site_name" content="{name}">\n'
                f'  <meta property="og:title" content="{title}">\n'
                f'  <meta property="og:description" content="{description}">\n'
                f'  <meta property="og:type" content="website">\n'
                f'  <meta property="og:url" content="{escaped_url}">\n'
                f'  <meta property="og:image" content="{image}">\n'
                f'  <meta property="og:image:type" content="image/png">\n'
                f'  <meta property="og:image:width" content="1200">\n'
                f'  <meta property="og:image:height" content="630">\n'
                f'  <meta property="og:image:alt" content="{alt}">\n'
                f'  <meta name="twitter:card" content="summary_large_image">\n'
                f'  <meta name="twitter:title" content="{title}">\n'
                f'  <meta name="twitter:description" content="{description}">\n'
                f'  <meta name="twitter:image" content="{image}">\n'
                f'  <meta name="twitter:image:alt" content="{alt}">\n')
    if og_locale:
        metadata += f'  <meta property="og:locale" content="{og_locale}">\n'
    if share:
        for alternate, (language, alternate_og, _) in SHARE_LOCALES.items():
            alternate_path = _share_path(share["page"], alternate, share["route"])
            alternate_url = html.escape(identity["canonical_url"] + alternate_path, quote=True)
            metadata += f'  <link rel="alternate" hreflang="{language}" href="{alternate_url}">\n'
            if alternate == "en":
                metadata += f'  <link rel="alternate" hreflang="x-default" href="{alternate_url}">\n'
            if alternate != locale and alternate_og:
                metadata += f'  <meta property="og:locale:alternate" content="{alternate_og}">\n'
    if "</head>" not in result.lower():
        # The existing development page uses HTML's implicit-head syntax.
        # Make that head explicit without changing any example/body content.
        require(not re.search(r"<head\b", result, re.IGNORECASE)
                and len(re.findall(r"<body\b", result, re.IGNORECASE)) == 1
                and len(re.findall(r"<html\b", result, re.IGNORECASE)) == 1,
                "HTML head seam changed")
        result = re.sub(r"(<html\b[^>]*>)", r"\1<head>", result, count=1, flags=re.IGNORECASE)
        return re.sub(r"(?=<body\b)", lambda _: metadata + "</head>", result, count=1, flags=re.IGNORECASE)
    require(result.lower().count("</head>") == 1, "HTML head seam changed")
    return re.sub(r"</head>", lambda _: metadata + "</head>", result, count=1, flags=re.IGNORECASE)


def _app(source: str, identity: dict, mapping: dict[str, str]) -> str:
    result = _rewrite_links(_display(source, identity), mapping)
    result = re.sub(r"https://github\.com/[^/\s'\"]+/[^/\s'\"]+/blob/main/PROJECT_STATE\.md",
                    lambda _: identity["repository_url"].rstrip("/") + "/blob/main/PROJECT_STATE.md", result)
    # Data files remain exact records. Translate only the project label when
    # source notes are rendered, using the same escaping path as all other text.
    display = ("const skandiskDisplayText = value => "
               + json.dumps(identity["legacy_display_names"], ensure_ascii=False)
               + ".reduce((text, oldName) => text.split(oldName).join("
               + json.dumps(identity["name"], ensure_ascii=False)
               + "), String(value ?? ''));\n")
    seam = "const esc = value => String(value ?? '').replace"
    require(result.count(seam) == 1, "site escaping seam changed")
    result = result.replace(seam, display + "const esc = value => skandiskDisplayText(value).replace", 1)
    return result


def _default_anki_transform(apkg, tsv, identity):
    from uscan_skandisk_anki_v11 import transform_package
    return transform_package(apkg, tsv, identity)


def _import_guide(identity: dict, receipts: dict) -> bytes:
    prefixes, note_types = set(), set()
    for receipt in receipts.values():
        migration = receipt.get("existing_collection_migration", {})
        if migration.get("deck_prefix_from") and migration.get("deck_prefix_to"):
            prefixes.add((migration["deck_prefix_from"], migration["deck_prefix_to"]))
        for row in migration.get("notetypes", []):
            if row.get("from") and row.get("to"):
                note_types.add((row["from"], row["to"]))
    lines = [identity["name"] + " — Anki import guide", "", "New collections", "",
        "Import the .apkg file first so Anki installs the note type and any bundled audio.",
        "If you're installing an add-on deck, import its base decks first.",
        "", "Updating an existing collection", "",
        "1. Back up your Anki collection and finish any prerequisite imports.",
        "2. In the deck list, rename your existing root deck (keeping all subdecks and cards):"]
    lines.extend("   " + old + " -> " + new for old, new in sorted(prefixes))
    lines.append("3. In Manage Note Types, rename the existing note type without changing its fields or templates:")
    lines.extend("   " + old + " -> " + new for old, new in sorted(note_types))
    lines.extend([
        "4. Import the " + identity["name"] + " .apkg using the update settings so your existing notes and cards stay intact.",
        "5. Check that your cards, schedules, and review history are still there.",
        "", "Anki won't rename existing decks or note types for you. If the new name already exists, resolve the name conflict first instead of deleting notes.",
        "This package keeps note GUIDs, IDs, fields, templates, timestamps, and media unchanged.",
        "", "Importing the TSV file", "",
        "Import the matching .apkg first, then import the .tsv with HTML enabled and the GUID column mapped (a TSV alone won't install the note type or audio).",
        "On Anki's TSV import screen, make sure the selected note type matches the " + identity["name"] + " name above instead of Basic.",
        "", "File hashes and migration receipts are in the accompanying package manifest.", ""])
    return "\n".join(lines).encode("utf-8")


def _write(root: Path, name: str, data: bytes):
    target = root / safe_relative(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def _verify_downloads(manifest, files, source_manifest, originals, identity, transform):
    document = read_json(files[DOWNLOAD_MANIFEST].read_bytes())
    require(document.get("schema") == "skandisk_downloads_v1"
            and document.get("name") == identity["name"]
            and document.get("source_manifest_sha256") == manifest["inputs"]["source_manifest_sha256"]
            and document.get("legacy_downloads_preserved") is True,
            "download manifest identity mismatch")
    expected_packages, expected_receipts = {}, {}
    protected_roles = _successor_download_roles(originals)
    protected_paths = set(protected_roles.values())
    require(document.get("successor_download_roles") == protected_roles,
            "successor download roles differ from the bound learner curriculum")
    for name in sorted(originals):
        if not name.startswith("downloads/") or not name.endswith(".apkg"):
            continue
        if name in protected_paths or name.startswith("downloads/v2/"):
            require(name in files and files[name].read_bytes() == originals[name].read_bytes(),
                    "reviewed successor package bytes were changed: " + name)
            require(manifest.get("download_names", {}).get(name) == name,
                    "reviewed successor package path was remapped: " + name)
            expected_packages[name] = {"sha256": sha(originals[name].read_bytes()),
                                       "bytes": originals[name].stat().st_size,
                                       "source_path": name,
                                       "source_sha256": source_manifest["files"][name]}
            continue
        tsv_name = name[:-5] + ".tsv"
        tsv = originals[tsv_name].read_bytes() if tsv_name in originals else None
        recomputed = transform(originals[name].read_bytes(), tsv, identity)
        new_name = _branded_path(name, identity)
        require(new_name in files and files[new_name].read_bytes() == recomputed["apkg"],
                "branded APKG differs from its protected source transformation: " + new_name)
        expected_receipts[new_name] = recomputed["receipt"]
        for old, new, data in [(name, new_name, recomputed["apkg"])] + (
                [(tsv_name, _branded_path(tsv_name, identity), recomputed["tsv"])] if tsv is not None else []):
            require(new in files and files[new].read_bytes() == data,
                    "branded download differs from its source transformation: " + new)
            require(manifest.get("download_names", {}).get(old) == new,
                    "download presentation mapping mismatch")
            expected_packages[new] = {"sha256": sha(data), "bytes": len(data),
                                      "source_path": old, "source_sha256": source_manifest["files"][old]}
    for role, name in protected_roles.items():
        require(name in files and files[name].read_bytes() == originals[name].read_bytes(),
                "reviewed successor download bytes were changed: " + role)
        require(manifest.get("download_names", {}).get(name) == name,
                "reviewed successor download path was remapped: " + role)
        expected_packages[name] = {"sha256": sha(originals[name].read_bytes()),
                                   "bytes": originals[name].stat().st_size,
                                   "source_path": name,
                                   "source_sha256": source_manifest["files"][name]}
    require(document.get("packages") == expected_packages, "nested download hash/size/source binding mismatch")
    require(document.get("anki_migrations") == expected_receipts
            and manifest.get("anki_migrations") == expected_receipts, "Anki migration receipt mismatch")


def _successor_download_roles(originals):
    """Return exact role paths that must survive presentation byte-for-byte."""
    curriculum_path = originals.get("data/curriculum.json")
    if curriculum_path is None:
        return {}
    curriculum = read_json(curriculum_path.read_bytes())
    if curriculum.get("edition_binding") != "successor":
        return {}
    require(curriculum.get("edition_status") == "preview",
            "successor download binding must remain visibly marked as a preview")
    downloads = curriculum.get("downloads")
    require(isinstance(downloads, dict), "successor download roles are missing")
    role_keys = ("fresh_apkg", "upgrade_apkg", "frequency_preview_upgrade_apkg",
                 "tsv", "readme", "attribution")
    result = {}
    for role in role_keys:
        value = downloads.get(role)
        if value is None and role == "frequency_preview_upgrade_apkg":
            continue
        require(isinstance(value, str) and value.startswith("./downloads/"),
                "successor download role must use a site-relative downloads path: " + role)
        name = safe_relative(value[2:])
        require(name in originals, "successor download role is absent from the closed source site: " + role)
        expected_suffix = {"fresh_apkg": ".apkg", "upgrade_apkg": ".apkg",
                           "frequency_preview_upgrade_apkg": ".apkg", "tsv": ".tsv",
                           "readme": ".txt", "attribution": ".md"}[role]
        require(PurePosixPath(name).suffix.lower() == expected_suffix,
                "successor download role has the wrong file type: " + role)
        require(name not in result.values(), "successor download roles must have distinct paths")
        result[role] = name
    require({"fresh_apkg", "upgrade_apkg", "tsv", "readme", "attribution"} <= set(result),
            "successor download roles are incomplete")
    return result


def audit(output: Path, *, source_site: Path | None = None, anki_transform=None) -> dict:
    require(source_site is not None, "the original source site is required for preservation verification")
    manifest, files = verify_closed_site(Path(output), schemas={SCHEMA})
    require(manifest.get("manifest_closure") == {"base": "site-root", "excluded": [MANIFEST]},
            "presentation manifest closure mismatch")
    upstream_bytes = files[UPSTREAM_MANIFEST].read_bytes()
    require(sha(upstream_bytes) == manifest["inputs"]["source_manifest_sha256"],
            "upstream manifest identity mismatch")
    identity_bytes = files[IDENTITY_INPUT].read_bytes()
    require(sha(identity_bytes) == manifest["inputs"]["identity_sha256"], "project identity input hash mismatch")
    identity = _identity_document(identity_bytes)
    require(isinstance(manifest.get("identity"), dict)
            and all(manifest["identity"].get(key) == identity[key]
                    for key in ("name", "description", "repository_url")),
            "public project identity differs from its input")
    canonical_url(manifest["identity"].get("canonical_url"))
    if source_site is not None:
        source_manifest, originals = verify_closed_site(Path(source_site), schemas=SOURCE_SCHEMAS)
        require(originals[MANIFEST].read_bytes() == upstream_bytes, "wrong upstream site")
        before = read_json(originals["data/curriculum.json"].read_bytes())
        after = read_json(files["data/curriculum.json"].read_bytes())
        require(after.get("title") == identity["name"], "curriculum display name mismatch")
        require(before.get("entries") == after.get("entries"), "presentation changed learner entries")
        nonpresentation = copy.deepcopy(after)
        for key in ("title", "description", "downloads", "site_manifest_path"):
            if key in before:
                nonpresentation[key] = copy.deepcopy(before[key])
            else:
                nonpresentation.pop(key, None)
        require(before == nonpresentation, "presentation changed learner metadata outside its display contract")
        for name, original in originals.items():
            public_html = name.endswith(".html") and not name.startswith("provenance/")
            if name not in {MANIFEST, "app.js", "data/curriculum.json"} and not public_html:
                require(name in files and original.read_bytes() == files[name].read_bytes(),
                        "presentation changed preserved source file: " + name)
        require(source_manifest.get("counts", before.get("counts")) == manifest["counts"],
                "presentation changed inventory counts")
        expected_preservation = {"entry_records_preserved": True, "entry_order_preserved": True,
                                 "legacy_downloads_preserved": True,
                                 "media_files_preserved": sum(name.startswith("media/") for name in originals)}
        require(manifest.get("preservation") == expected_preservation, "preservation summary mismatch")
        _verify_downloads(manifest, files, source_manifest, originals, identity,
                          anki_transform or _default_anki_transform)
    return {"passed": True, "files": len(files) - 1,
            "entry_records_preserved": manifest["preservation"]["entry_records_preserved"],
            "source_manifest_sha256": manifest["inputs"]["source_manifest_sha256"]}


def build(source_site: Path, output: Path, *, identity_path: Path | None = None,
          canonical_url: str | None = None, anki_transform=None) -> dict:
    source_site, output = Path(source_site).absolute(), Path(output).absolute()
    _no_symlink_ancestors(output)
    require(not output.exists() and not output.is_symlink(), "use a fresh presentation output directory")
    source_resolved, output_resolved = source_site.resolve(), output.resolve()
    require(source_resolved != output_resolved and source_resolved not in output_resolved.parents
            and output_resolved not in source_resolved.parents, "source and output paths overlap")
    source_manifest, originals = verify_closed_site(source_site, schemas=SOURCE_SCHEMAS)
    for name in ("index.html", "app.js", "data/curriculum.json"):
        require(name in originals, "missing site input: " + name)
    identity_path = Path(identity_path or IDENTITY)
    identity, identity_raw = load_identity(identity_path)
    if canonical_url is not None:
        identity["canonical_url"] = globals()["canonical_url"](canonical_url)
    required_new = {UPSTREAM_MANIFEST, IDENTITY_INPUT, DOWNLOAD_MANIFEST, IMPORT_GUIDE,
                    "skandisk-icon.svg", SHARE_IMAGE.name, "robots.txt", "sitemap.xml"}
    require(not required_new & set(originals), "input conflicts with presentation outputs")
    curriculum = read_json(originals["data/curriculum.json"].read_bytes())
    require(isinstance(curriculum, dict) and isinstance(curriculum.get("entries"), list),
            "invalid learner curriculum")
    before = copy.deepcopy(curriculum)
    changed: dict[str, bytes] = {}
    mapping: dict[str, str] = {}
    receipts = {}
    packages = {}
    successor_roles = _successor_download_roles(originals)
    successor_paths = set(successor_roles.values())
    transform = anki_transform or _default_anki_transform
    for name in sorted(originals):
        if not name.startswith("downloads/") or not name.endswith(".apkg"):
            continue
        if name in successor_paths or name.startswith("downloads/v2/"):
            mapping[name] = name
            packages[name] = {"sha256": sha(originals[name].read_bytes()),
                              "bytes": originals[name].stat().st_size,
                              "source_path": name,
                              "source_sha256": source_manifest["files"][name]}
            continue
        tsv_name = name[:-5] + ".tsv"
        tsv_bytes = originals[tsv_name].read_bytes() if tsv_name in originals else None
        migrated = transform(originals[name].read_bytes(), tsv_bytes, identity)
        require(isinstance(migrated, dict) and isinstance(migrated.get("apkg"), bytes)
                and isinstance(migrated.get("receipt"), dict), "invalid Anki migration result")
        new_name = _branded_path(name, identity)
        require(new_name not in originals and new_name not in changed, "branded download path collision")
        changed[new_name] = migrated["apkg"]
        mapping[name] = new_name
        receipts[new_name] = migrated["receipt"]
        packages[new_name] = {"sha256": sha(migrated["apkg"]), "bytes": len(migrated["apkg"]),
                              "source_path": name, "source_sha256": source_manifest["files"][name]}
        if tsv_bytes is not None:
            require(isinstance(migrated.get("tsv"), bytes), "Anki migration omitted matching TSV")
            new_tsv = _branded_path(tsv_name, identity)
            require(new_tsv not in originals and new_tsv not in changed, "branded TSV path collision")
            changed[new_tsv] = migrated["tsv"]
            mapping[tsv_name] = new_tsv
            packages[new_tsv] = {"sha256": sha(migrated["tsv"]), "bytes": len(migrated["tsv"]),
                                 "source_path": tsv_name, "source_sha256": source_manifest["files"][tsv_name]}
    # New copies carry current product labels; old receipts and downloaded
    # artifact bytes retain their original paths for compatibility/provenance.
    for role, name in successor_roles.items():
        mapping[name] = name
        packages[name] = {"sha256": sha(originals[name].read_bytes()),
                          "bytes": originals[name].stat().st_size,
                          "source_path": name,
                          "source_sha256": source_manifest["files"][name]}
    for name, path in originals.items():
        if (name not in successor_paths and not name.startswith("downloads/v2/")
                and name.startswith("downloads/")
                and PurePosixPath(name).suffix in {".md", ".txt"}):
            new_name = _branded_path(name, identity)
            require(new_name not in originals and new_name not in changed, "branded document path collision")
            mapping[name] = new_name
            changed[new_name] = _display(path.read_text("utf-8"), identity).encode("utf-8")
    if "downloads/manifest.json" in originals:
        mapping["downloads/manifest.json"] = DOWNLOAD_MANIFEST
    for name in list(changed):
        if PurePosixPath(name).suffix in {".md", ".txt"}:
            text = _rewrite_links(changed[name].decode("utf-8"), mapping)
            if packages:
                text += "\nExisting Anki collections: follow skandisk-import-guide.txt before importing this package.\n"
                text += "Current package file hashes: skandisk-package-manifest.json.\n"
            changed[name] = text.encode("utf-8")
    curriculum["title"] = identity["name"]
    if isinstance(curriculum.get("description"), str):
        curriculum["description"] = _display(curriculum["description"], identity)
    downloads = curriculum.get("downloads")
    if downloads is None:
        # Historical preview metadata predates the downloads object; its
        # app.js fallback names a single known package. Make that selection
        # explicit in the new presentation instead of leaving stale URLs.
        preview_apkg = "downloads/universal-skandinavian-preview.apkg"
        require(preview_apkg in mapping, "legacy curriculum has no unambiguous primary package")
        downloads = {"apkg": "./" + preview_apkg,
                     "tsv": "./" + preview_apkg[:-5] + ".tsv", "readme": "./downloads/README.txt"}
        curriculum["downloads"] = downloads
    if isinstance(downloads, dict):
        for key, value in list(downloads.items()):
            if isinstance(value, str):
                downloads[key] = _rewrite_links(value, mapping)
        downloads["manifest"] = "./" + DOWNLOAD_MANIFEST
        if packages:
            downloads["import_guide"] = "./" + IMPORT_GUIDE
    curriculum["site_manifest_path"] = "./" + MANIFEST
    require(curriculum["entries"] == before["entries"], "branding changed learner records")
    changed["data/curriculum.json"] = json_bytes(curriculum)
    url = identity["canonical_url"]
    public_urls = set()
    for name, path in originals.items():
        # Prior packaging stages retain original HTML as source evidence.
        # Only public pages receive the current presentation identity.
        if name.endswith(".html") and not name.startswith("provenance/"):
            page_url = url if name == "index.html" else url + name
            depth = len(PurePosixPath(name).parent.parts)
            icon_href = ("../" * depth if depth else "./") + "skandisk-icon.svg"
            changed[name] = _html(path.read_text("utf-8"), identity, page_url, mapping,
                                  main=name == "index.html", icon_href=icon_href).encode("utf-8")
            public_urls.add(page_url)
    app = _app(originals["app.js"].read_text("utf-8"), identity, mapping)
    # Keep navigable paths relative: canonical metadata must not redirect a
    # working Pages/local build to a domain that is not yet serving the site.
    if packages:
        # UI variants use different router declarations. A standalone listener
        # adds the import-guide link without changing learner routing logic.
        app += ("\nfunction skandiskImportNotice() {\n"
                "  if (!location.hash.startsWith('#downloads') || document.getElementById('skandisk-import-notice')) return;\n"
                "  const host = document.querySelector('main'); if (!host) return;\n"
                "  const notice = document.createElement('aside'); notice.id = 'skandisk-import-notice'; notice.className = 'notice';\n"
                "  const label = document.createElement('span'); label.dataset.i18n = 'learner.downloads.update';\n"
                "  label.textContent = 'Already using an older Anki deck?'; const link = document.createElement('a');\n"
                "  link.href = './downloads/skandisk-import-guide.txt'; link.textContent = 'Read the import guide before updating.';\n"
                "  link.dataset.i18n = 'learner.downloads.importGuide'; notice.append(label, ' ', link); host.prepend(notice);\n"
                "  window.UscanLocalization?.ready().then(locale => locale.apply(notice)).catch(() => {});\n"
                "}\nwindow.addEventListener('hashchange', () => setTimeout(skandiskImportNotice, 0));\n"
                "new MutationObserver(skandiskImportNotice).observe(document.querySelector('main'), {childList:true});\n"
                "skandiskImportNotice();\n")
    changed["app.js"] = app.encode("utf-8")
    # The upstream full-edition template has a historical preview noscript URL.
    # Bind this fallback to the actual selected curriculum download instead.
    def learner_fallback(source: str) -> str:
        if isinstance(downloads, dict) and isinstance(downloads.get("tsv"), str):
            return re.sub(r'(<noscript>.*?<a\b[^>]*href=)[\"\'][^\"\']+\.tsv[\"\']',
                          lambda m: m.group(1) + '"' + html.escape(downloads["tsv"], quote=True) + '"',
                          source, flags=re.DOTALL)
        return source

    changed["index.html"] = learner_fallback(changed["index.html"].decode("utf-8")).encode("utf-8")
    page_sources = {
        page: originals[page + ".html"].read_text("utf-8")
        for page in ("index", "translation", "dictionary") if page + ".html" in originals
    }
    for page, locale, route, title, description, routes in _share_variants(originals, curriculum):
        relative = _share_path(page, locale, route)
        name = relative or "index.html"
        require(name == page + ".html" or name not in originals and name not in changed,
                "localized page path collision: " + name)
        source = page_sources[page]
        share = {"page": page, "locale": locale, "route": route, "routes": routes,
                 "title": title.rstrip("."), "description": description}
        rendered = _html(source, identity, url + relative, mapping, main=page == "index", share=share)
        if page == "index":
            rendered = learner_fallback(rendered)
        changed[name] = rendered.encode("utf-8")
        public_urls.add(url + relative)
    changed[UPSTREAM_MANIFEST] = originals[MANIFEST].read_bytes()
    changed[IDENTITY_INPUT] = identity_raw
    changed[DOWNLOAD_MANIFEST] = json_bytes({"schema": "skandisk_downloads_v1", "name": identity["name"],
        "packages": packages, "anki_migrations": receipts,
        "successor_download_roles": successor_roles,
        "legacy_downloads_preserved": True, "source_manifest_sha256": sha(changed[UPSTREAM_MANIFEST])})
    changed[IMPORT_GUIDE] = _import_guide(identity, receipts)
    changed["skandisk-icon.svg"] = EMBLEM.read_bytes()
    changed[SHARE_IMAGE.name] = SHARE_IMAGE.read_bytes()
    changed["robots.txt"] = ("User-agent: *\nAllow: /\nSitemap: " + url + "sitemap.xml\n").encode("utf-8")
    changed["sitemap.xml"] = ('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f'  <url><loc>{html.escape(page_url)}</loc></url>\n' for page_url in sorted(public_urls))
        + '</urlset>\n').encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".skandisk-build-", dir=output.parent) as temporary:
        staging = Path(temporary) / "site"
        staging.mkdir()
        for name, path in originals.items():
            if name != MANIFEST:
                _write(staging, name, changed.get(name, path.read_bytes()))
        for name, data in changed.items():
            _write(staging, name, data)
        file_hashes = {name: sha(path.read_bytes()) for name, path in _files(staging).items()}
        inputs = {"source_manifest_sha256": sha(changed[UPSTREAM_MANIFEST]),
                  "identity_sha256": sha(identity_raw), "presentation_builder_sha256": sha(Path(__file__).read_bytes())}
        if packages and anki_transform is None:
            inputs["anki_migration_sha256"] = sha(Path(__file__).with_name("uscan_skandisk_anki_v11.py").read_bytes())
        manifest = {"schema": SCHEMA,
            "identity": {k: identity[k] for k in ("name", "description", "canonical_url", "repository_url")},
            "inputs": inputs,
            "upstream": {"schema": source_manifest["schema"], "manifest": UPSTREAM_MANIFEST,
                         "edition": source_manifest.get("edition"), "preview_id": source_manifest.get("preview_id")},
            "counts": source_manifest.get("counts", before.get("counts")),
            "preservation": {"entry_records_preserved": True, "entry_order_preserved": True,
                             "legacy_downloads_preserved": True,
                             "media_files_preserved": sum(name.startswith("media/") for name in originals)},
            "download_names": mapping, "anki_migrations": receipts,
            "publication": {"deployed": False, "canonical_url_is_configuration": True},
            "manifest_closure": {"base": "site-root", "excluded": [MANIFEST]}, "files": file_hashes}
        _write(staging, MANIFEST, json_bytes(manifest))
        audit(staging, source_site=source_site, anki_transform=transform)
        staging.rename(output)
    return manifest


def archive_site(site: Path, destination: Path):
    verify_closed_site(Path(site), schemas={SCHEMA})
    _no_symlink_ancestors(Path(destination))
    require(not destination.exists(), "use a fresh archive path")
    require(Path(site).resolve() not in Path(destination).resolve().parents, "archive must be outside the site")
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, path in _files(Path(site)).items():
            info = zipfile.ZipInfo(name, date_time=(2026, 11, 12, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-site", required=True, type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--output", type=Path)
    action.add_argument("--verify", type=Path)
    parser.add_argument("--identity", type=Path, default=IDENTITY)
    parser.add_argument("--canonical-url")
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if args.verify:
        require(args.archive is None, "--archive requires --output")
        result = audit(args.verify, source_site=args.source_site)
    else:
        result = build(args.source_site, args.output, identity_path=args.identity, canonical_url=args.canonical_url)
        if args.archive:
            archive_site(args.output, args.archive)
        result = {"passed": True, "schema": result["schema"], "files": len(result["files"]),
                  "entries": result.get("counts"), "canonical_url": result["identity"]["canonical_url"]}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
