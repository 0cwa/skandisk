"""Apply Skandisk display names to copies of existing legacy Anki packages.

This is a presentation overlay, not a new learner edition. It changes only
deck/notetype names in collection.anki2 and matching TSV import directives.
Note GUIDs, IDs, fields, templates, scheduling, media, and modification epochs
remain exactly as supplied. Historical producers and their outputs stay intact.

Anki resolves imported decks by name. A package cannot rename an installed
deck/notetype: existing users must rename those labels in Anki before import.
The receipt describes that boundary; structural validation is not backend proof.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import platform
import re
import sqlite3
from typing import Any, Mapping
import zipfile
import zlib


SCHEMA = "skandisk_anki_display_overlay_v1"
PACKAGING_REVISION = 1
DATABASE_MEMBER = "collection.anki2"
ZIP_TIMESTAMP = (2026, 11, 12, 0, 0, 0)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: Any) -> bytes:
    def encode_blob(item: Any) -> Any:
        if isinstance(item, bytes):
            return {"sqlite_blob_hex": item.hex()}
        raise TypeError(f"unsupported JSON value: {type(item).__name__}")

    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=encode_blob).encode("utf-8")


def _prefixes(identity: Mapping[str, Any]) -> tuple[str, str]:
    settings = identity.get("anki", {})
    old, new = settings.get("legacy_display_prefix"), settings.get("display_prefix")
    for prefix in (old, new):
        if (not isinstance(prefix, str) or not prefix.strip() or prefix != prefix.strip()
                or any(char in prefix for char in ("\r", "\n", "\t", "::"))):
            raise ValueError("Anki display prefixes must be nonempty single labels")
    if old == new or new != identity.get("name"):
        raise ValueError("Anki display prefix must match the distinct public project name")
    return old, new


def _has_prefix(name: str, prefix: str) -> bool:
    return name == prefix or name.startswith(prefix + " ") or name.startswith(prefix + "::")


def display_name(name: str, identity: Mapping[str, Any]) -> str:
    """Replace only the project prefix, preserving cohort and preview labels."""
    old, new = _prefixes(identity)
    return new + name[len(old):] if _has_prefix(name, old) else name


def _archive(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        names = package.namelist()
        if len(names) != len(set(names)):
            raise ValueError("duplicate APKG archive members are not supported")
        databases = [name for name in names if name.startswith("collection.anki")]
        if databases != [DATABASE_MEMBER] or "meta" in names:
            raise ValueError("only legacy collection.anki2 APKGs are supported; preserve modern packages unchanged")
        if "media" not in names:
            raise ValueError("APKG is missing its media manifest")
        members = {name: package.read(name) for name in names}
    media = json.loads(members["media"])
    if not isinstance(media, dict) or any(key not in members for key in media):
        raise ValueError("APKG media manifest references missing members")
    return members


def _connection(data: bytes) -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.deserialize(data)
    if connection.execute("PRAGMA integrity_check").fetchone() != ("ok",):
        connection.close()
        raise ValueError("invalid APKG SQLite database")
    return connection


def _snapshot(connection: sqlite3.Connection) -> dict[str, Any]:
    """Compare every table and schema object, including unrecognised metadata."""
    schema = connection.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name"
    ).fetchall()
    tables = {}
    for kind, name, _, _ in schema:
        if kind != "table":
            continue
        escaped = '"' + name.replace('"', '""') + '"'
        cursor = connection.execute("SELECT * FROM " + escaped)
        columns = [column[0] for column in cursor.description]
        rows = [list(row) for row in cursor.fetchall()]
        if name == "col":
            if len(rows) != 1:
                raise ValueError("APKG must contain exactly one collection record")
            for key in ("models", "decks"):
                index = columns.index(key)
                rows[0][index] = json.loads(rows[0][index])
        tables[name] = {"columns": columns, "rows": sorted(rows, key=_json_bytes)}
    if not {"col", "notes", "cards", "revlog"}.issubset(tables):
        raise ValueError("APKG is missing a required legacy Anki table")
    return {"schema": schema, "tables": tables}


def _collection_part(snapshot: dict[str, Any], key: str) -> dict[str, Any]:
    table = snapshot["tables"]["col"]
    return table["rows"][0][table["columns"].index(key)]


def _rename_objects(objects: dict[str, Any], identity: Mapping[str, Any]) -> list[dict[str, Any]]:
    names: set[str] = set()
    changes = []
    for identifier, item in sorted(objects.items()):
        before = item["name"]
        after = display_name(before, identity)
        if after.casefold() in names:
            raise ValueError("Anki display-name migration would create a name collision")
        names.add(after.casefold())
        if before != after:
            changes.append({"id": item["id"], "from": before, "to": after})
            item["name"] = after
    return changes


def _tsv(data: bytes, before: dict[str, Any], after: dict[str, Any]) -> bytes:
    """Touch directives only; quoted GUIDs, note fields and newlines are opaque."""
    replacements = {}
    for directive, key in ((b"notetype", "models"), (b"deck", "decks")):
        source_names = {item["name"]: identifier
                        for identifier, item in _collection_part(before, key).items()}
        pattern = re.compile(rb"(?m)^#" + directive + rb":([^\r\n]*)")
        matches = list(pattern.finditer(data))
        if len(matches) != 1:
            raise ValueError("paired TSV must have exactly one #" + directive.decode() + " directive")
        match = matches[0]
        name = match.group(1).decode("utf-8")
        if name not in source_names:
            raise ValueError("TSV " + directive.decode() + " does not match the paired APKG")
        new_name = _collection_part(after, key)[source_names[name]]["name"]
        replacements[match.span(1)] = new_name.encode("utf-8")
    for (start, end), replacement in sorted(replacements.items(), reverse=True):
        data = data[:start] + replacement + data[end:]
    return data


def _pack(members: dict[str, bytes]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as package:
        for name, data in sorted(members.items()):
            info = zipfile.ZipInfo(name, date_time=ZIP_TIMESTAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            package.writestr(info, data, compresslevel=9)
    return output.getvalue()


def transform_package(apkg: bytes, tsv: bytes | None, identity: Mapping[str, Any]) -> dict[str, Any]:
    """Return branded bytes and a reproducible compatibility audit; never mutate input.

    Deliberately does not change note/model modification epochs: branding must not
    override a learner's newer edits or impersonate a semantic publication revision.
    """
    old, new = _prefixes(identity)
    members = _archive(apkg)
    connection = _connection(members[DATABASE_MEMBER])
    try:
        before = _snapshot(connection)
        expected = deepcopy(before)
        changes = {key: _rename_objects(_collection_part(expected, key), identity)
                   for key in ("models", "decks")}
        if not any(_has_prefix(item["name"], prefix)
                   for key in ("models", "decks")
                   for item in _collection_part(before, key).values()
                   for prefix in (old, new)):
            raise ValueError("APKG has no recognised project display names")
        changed = any(changes.values())
        if changed:
            connection.execute(
                "UPDATE col SET models=?,decks=?",
                tuple(_json_bytes(_collection_part(expected, key)).decode("utf-8")
                      for key in ("models", "decks")),
            )
            connection.commit()
        after = _snapshot(connection)
        if after != expected:
            raise ValueError("branding changed protected APKG data")
        members[DATABASE_MEMBER] = connection.serialize()
    finally:
        connection.close()
    branded = _pack(members) if changed else apkg
    branded_tsv = _tsv(tsv, before, after) if tsv is not None else None
    source_members = _archive(apkg)
    output_members = _archive(branded)
    if any(source_members[name] != output_members[name]
           for name in source_members if name != DATABASE_MEMBER):
        raise ValueError("branding changed an APKG media/archive member")

    # Hash all database content after restoring the changed labels in memory.
    # This includes GUIDs, salts embedded in metadata, every ID, fields/templates,
    # modification epochs, schedules, review history, and configuration.
    protected = deepcopy(after)
    for key, renamed in changes.items():
        for change in renamed:
            _collection_part(protected, key)[str(change["id"])]["name"] = change["from"]
    if protected != before:
        raise ValueError("protected Anki identity audit failed")
    media_hashes = {name: sha256(data) for name, data in source_members.items()
                   if name != DATABASE_MEMBER}
    receipt = {
        "schema": SCHEMA,
        "packaging_revision": PACKAGING_REVISION,
        "build_runtime": {"python": platform.python_version(),
                          "sqlite": sqlite3.sqlite_version, "zlib": zlib.ZLIB_VERSION},
        "semantic_revision_changed": False,
        "source_apkg_sha256": sha256(apkg),
        "apkg_sha256": sha256(branded),
        "source_tsv_sha256": sha256(tsv) if tsv is not None else None,
        "tsv_sha256": sha256(branded_tsv) if branded_tsv is not None else None,
        "display_changes": changes,
        "notes": len(before["tables"]["notes"]["rows"]),
        "cards": len(before["tables"]["cards"]["rows"]),
        "media_files": len(json.loads(source_members["media"])),
        "protected_database_sha256": sha256(_json_bytes(protected)),
        "unchanged_media_members_sha256": sha256(_json_bytes(media_hashes)),
        "structural_identity_preserved": True,
        "backend_validation": "not_run_by_transform",
        "existing_collection_migration": {
            "mode": "rename_existing_labels_before_import",
            "deck_prefix_from": old,
            "deck_prefix_to": new,
            "notetypes": changes["models"],
            "direct_import_renames_existing": False,
            "tsv_requires_matching_notetype": True,
        },
    }
    return {"apkg": branded, "tsv": branded_tsv, "receipt": receipt}


def branded_filename(source: str, identity: Mapping[str, Any]) -> str:
    prefix = identity["download_prefix"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", prefix):
        raise ValueError("download_prefix must be a safe filename prefix")
    name = Path(source).name
    if name.startswith("universal-skandinavian-"):
        return prefix + name[len("universal-skandinavian"):]
    return name if name.startswith(prefix + "-") else prefix + "-" + name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apkg", required=True, type=Path)
    parser.add_argument("--tsv", type=Path)
    parser.add_argument("--identity", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--verify", action="store_true", help="rebuild and compare an existing output directory")
    args = parser.parse_args()
    identity = json.loads(args.identity.read_text(encoding="utf-8"))
    result = transform_package(args.apkg.read_bytes(), args.tsv.read_bytes() if args.tsv else None, identity)
    outputs = {branded_filename(args.apkg.name, identity): result["apkg"],
               "skandisk-anki-branding.json": _json_bytes(result["receipt"]) + b"\n"}
    if args.tsv:
        outputs[branded_filename(args.tsv.name, identity)] = result["tsv"]
    if args.verify:
        for name, expected in outputs.items():
            if (args.output / name).read_bytes() != expected:
                raise SystemExit("verification mismatch: " + name)
    else:
        args.output.mkdir(parents=True, exist_ok=False)
        for name, data in outputs.items():
            (args.output / name).write_bytes(data)
    print(json.dumps({"verified": args.verify, "notes": result["receipt"]["notes"],
                      "cards": result["receipt"]["cards"],
                      "packaging_revision": PACKAGING_REVISION}))


if __name__ == "__main__":
    main()
