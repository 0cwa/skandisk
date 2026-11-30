#!/usr/bin/env python3
"""Bind safe lesson translations to the active 0.2 course revision."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "learner-site"
EDITORIAL_LOCALES = ("sv", "da", "nb")
EDITION = "machine-recommended-0.2"


def read(path):
    return json.loads(path.read_text("utf-8"))


def matched_text(source_text, candidate_text, translation):
    return translation if source_text == candidate_text else None


def build_project():
    source_bytes = (SITE / "lessons-0.2.json").read_bytes()
    source = read(SITE / "lessons-0.2.json")["lessons"]
    candidates = {lesson["id"]: lesson for lesson in read(SITE / "lessons.json")["lessons"]}
    source_sha256 = hashlib.sha256(source_bytes).hexdigest()
    locale = "project"
    candidate_copy = read(SITE / "locales" / "lessons" / f"{locale}.json")
    lessons = {}
    for lesson in source:
        candidate = candidates[lesson["id"]]
        copy = candidate_copy[lesson["id"]]
        fields = {
            "title": matched_text(lesson["title"], candidate["title"], copy["title"]),
            "summary": matched_text(lesson["summary"], candidate["summary"], copy["summary"]),
            "rules": [],
            "examples": [],
            "quiz": None,
        }
        for rule in lesson["rules"]:
            try:
                index = candidate["rules"].index(rule)
            except ValueError:
                fields["rules"].append(None)
            else:
                fields["rules"].append(copy["rules"][index])
        for example in lesson["examples"]:
            match = next((index for index, candidate_example in enumerate(candidate["examples"])
                          if candidate_example == example), None)
            if match is None:
                fields["examples"].append({"translation": None, "note": None})
            else:
                example_copy = copy["examples"][match]
                fields["examples"].append({
                    "translation": example_copy["translation"], "note": example_copy["note"]})
        if candidate["quiz"] == lesson["quiz"]:
            fields["quiz"] = copy["quiz"]
        lessons[lesson["id"]] = fields
    return {"edition": EDITION, "source_sha256": source_sha256, "lessons": lessons}


def verify_editorial_locale(locale, source, source_sha256):
    bundle = read(SITE / "locales" / "lessons" / EDITION / f"{locale}.json")
    if bundle.get("edition") != EDITION or bundle.get("source_sha256") != source_sha256:
        raise SystemExit(f"{locale} lesson locale is not bound to the active 0.2 source")
    copies = bundle.get("lessons")
    if not isinstance(copies, dict) or set(copies) != {lesson["id"] for lesson in source}:
        raise SystemExit(f"{locale} lesson locale IDs do not match the active 0.2 source")
    for lesson in source:
        copy = copies[lesson["id"]]
        if (set(copy) != {"title", "summary", "rules", "examples", "quiz"}
                or not isinstance(copy["title"], str) or not copy["title"].strip()
                or not isinstance(copy["summary"], str) or not copy["summary"].strip()
                or len(copy["rules"]) != len(lesson["rules"])
                or len(copy["examples"]) != len(lesson["examples"])
                or set(copy["quiz"]) != {"question", "options", "explanation"}
                or len(copy["quiz"]["options"]) != len(lesson["quiz"]["options"])
                or not all(isinstance(text, str) and text.strip() for text in copy["rules"])
                or not all(isinstance(example, dict) and set(example) == {"translation", "note"}
                           and all(isinstance(example[key], str) for key in ("translation", "note"))
                           for example in copy["examples"])
                or not all(isinstance(text, str) and text.strip() for text in
                           [copy["quiz"]["question"], copy["quiz"]["explanation"], *copy["quiz"]["options"]])):
            raise SystemExit(f"{locale} lesson locale shape is invalid for {lesson['id']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="verify committed locale copies")
    args = parser.parse_args()
    directory = SITE / "locales" / "lessons" / EDITION
    directory.mkdir(parents=True, exist_ok=True)
    source_bytes = (SITE / "lessons-0.2.json").read_bytes()
    source_sha256 = hashlib.sha256(source_bytes).hexdigest()
    source = read(SITE / "lessons-0.2.json")["lessons"]
    for locale in EDITORIAL_LOCALES:
        verify_editorial_locale(locale, source, source_sha256)
    project = build_project()
    path = directory / "project.json"
    expected = (json.dumps(project, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if args.check:
        if not path.exists() or path.read_bytes() != expected:
            raise SystemExit(f"project lesson locale copy is stale: {path.relative_to(ROOT)}")
        print("0.2 lesson locale copies match their bound source and reviewed field shapes")
    else:
        path.write_bytes(expected)
        print("wrote the project-language 0.2 copy using exact source matches and English fallback")


if __name__ == "__main__":
    main()
