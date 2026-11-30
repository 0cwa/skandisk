#!/usr/bin/env python3
"""Project an explicit public learner bundle into the site curriculum shape."""
from copy import deepcopy
import re
from urllib.parse import unquote, urlsplit


DOWNLOAD_KEYS = frozenset({
    "fresh_apkg", "upgrade_apkg", "frequency_preview_upgrade_apkg",
    "tsv", "readme", "manifest", "attribution",
})
PREVIEW_KEYS = (
    "preview_id", "preview_metadata", "frequency_intent_preview",
    "recommended_meaning_preview", "context_preview", "successor_readiness",
)
PUBLIC_PROGRESS_KEY = "uscan-historical-v1-learning-v1"


def _artifact_path(value):
    if not isinstance(value, str) or not value.startswith("./downloads/"):
        raise ValueError("artifact paths must be relative to ./downloads/")
    if any(marker in value.lower() for marker in ("%2e", "%2f", "%5c")):
        raise ValueError("encoded path separators and dots are not allowed")
    if "\\" in value or "?" in value or "#" in value:
        raise ValueError("artifact paths cannot contain backslashes, queries, or fragments")
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
        raise ValueError("artifact paths must stay on this site")
    segments = unquote(parsed.path).split("/")
    if any(segment in ("", ".", "..") for segment in segments[2:]):
        raise ValueError("artifact paths cannot traverse directories")
    return value


def _reject_local_provenance(value):
    if isinstance(value, str) and re.search(r"(?:^|[\s\"'(])(?:/home/|/var/home/|~/agent-scratch/|[^\s\"']*agent-scratch/)", value):
        raise ValueError("curriculum contains a local or scratch provenance path")
    if isinstance(value, dict):
        for child in value.values():
            _reject_local_provenance(child)
    elif isinstance(value, list):
        for child in value:
            _reject_local_provenance(child)


def project_curriculum(source, *, metadata, downloads):
    """Return a site projection without changing the source curriculum.

    The caller supplies the canonical edition metadata and reviewed artifact
    paths. This function does not choose an edition, infer counts, or hash files.
    """
    if not isinstance(source, dict) or not isinstance(source.get("entries"), list):
        raise ValueError("source curriculum must contain an entries list")
    if not isinstance(source.get("counts"), dict):
        raise ValueError("source curriculum must contain counts")
    required_metadata = ("schema", "edition", "edition_id", "edition_label", "lessons_path")
    if any(not isinstance(metadata.get(key), str) or not metadata[key].strip() for key in required_metadata):
        raise ValueError("explicit schema, edition, edition ID, label, and lessons path are required")
    if metadata["lessons_path"] not in {"./lessons.json", "./lessons-0.2.json"}:
        raise ValueError("lesson path is outside the public lesson allowlist")
    if not isinstance(downloads, dict):
        raise ValueError("download paths must be supplied as a mapping")
    if set(downloads) - DOWNLOAD_KEYS:
        raise ValueError("download mapping contains an unsupported artifact key")
    for required in ("fresh_apkg", "upgrade_apkg", "tsv", "readme", "manifest", "attribution"):
        if required not in downloads:
            raise ValueError("missing required artifact path: " + required)
    safe_downloads = {key: _artifact_path(path) for key, path in downloads.items()}

    result = deepcopy(source)
    for key in PREVIEW_KEYS:
        result.pop(key, None)
    result.update({
        "schema": metadata["schema"],
        "edition": metadata["edition"],
        "edition_id": metadata["edition_id"],
        "edition_label": metadata["edition_label"],
        "edition_status": "canonical",
        "lessons_path": metadata["lessons_path"],
        "progress_migration_from": [PUBLIC_PROGRESS_KEY],
        "downloads": safe_downloads,
    })
    _reject_local_provenance(result)
    return result
