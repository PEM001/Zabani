#!/usr/bin/env python3
"""Build and verify Zabani's canonical vocabulary registry and statistics."""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REGISTRY_PATH = DATA / "vocabulary" / "registry.json"
STATISTICS_PATH = DATA / "vocabulary" / "statistics.json"


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def normalized_key(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    return " ".join(value.casefold().split())


def discover_vocabulary() -> list[tuple[Path, dict[str, Any]]]:
    found = []
    for path in sorted((DATA / "vocabulary").rglob("*.json")):
        if path.name in {"registry.json", "statistics.json"}:
            continue
        document = load_json(path)
        if isinstance(document, dict) and document.get("entity_type") == "vocabulary_entry":
            found.append((path, document))
    return found


def build_documents() -> tuple[dict[str, Any], dict[str, Any]]:
    records = discover_vocabulary()
    entries = []
    duplicate_keys: dict[str, str] = {}

    for path, document in records:
        primary = document.get("primary", {})
        language = document.get("language_context", {}).get("target_language")
        headword = primary.get("headword")
        if not isinstance(language, str) or not isinstance(headword, str):
            raise ValueError(f"{path.relative_to(ROOT)}: missing target_language or headword")

        normalized = normalized_key(headword)
        identity = primary.get("lexical_identity_key", "default")
        if not isinstance(identity, str) or not identity.strip():
            raise ValueError(f"{path.relative_to(ROOT)}: lexical_identity_key must be a non-empty string")
        key = f"{language}:{normalized}:{identity}"
        if key in duplicate_keys:
            other = duplicate_keys[key]
            raise ValueError(
                f"duplicate vocabulary key {key!r}: {other} and {path.relative_to(ROOT)}"
            )
        duplicate_keys[key] = str(path.relative_to(ROOT))

        senses = primary.get("senses", [])
        details = document.get("details", {})
        coverage = document.get("coverage", {})
        entry_id = document.get("id")
        if not isinstance(entry_id, str):
            raise ValueError(f"{path.relative_to(ROOT)}: missing string id")

        entries.append({
            "entry_id": entry_id,
            "headword": headword,
            "normalized_headword": normalized,
            "language_code": language,
            "entry_kind": primary.get("entry_kind", "lexeme"),
            "lexical_identity_key": identity,
            "duplicate_key": key,
            "lifecycle_status": document.get("lifecycle_status", "unknown"),
            "production_status": document.get("production_status", "draft"),
            "priority_tier": document.get("priority_tier", "unassigned"),
            "content_path": path.relative_to(ROOT).as_posix(),
            "sense_count": len(senses) if isinstance(senses, list) else 0,
            "word_form_count": len(details.get("word_forms", [])),
            "coverage_status": {
                name: value.get("status", "unknown")
                for name, value in coverage.items()
                if isinstance(value, dict)
            },
        })

    entries.sort(key=lambda item: (
        item["language_code"], item["normalized_headword"],
        item["lexical_identity_key"], item["entry_id"]
    ))

    entity_counts: Counter[str] = Counter()
    sense_count = 0
    word_form_count = 0
    cefr_counts: Counter[str] = Counter()
    lifecycle_counts: Counter[str] = Counter()
    production_counts: Counter[str] = Counter()
    priority_counts: Counter[str] = Counter()
    coverage_counts: dict[str, Counter[str]] = defaultdict(Counter)
    language_counts: dict[str, Counter[str]] = defaultdict(Counter)

    for entry in entries:
        sense_count += entry["sense_count"]
        word_form_count += entry["word_form_count"]
        lifecycle_counts[entry["lifecycle_status"]] += 1
        production_counts[entry["production_status"]] += 1
        priority_counts[entry["priority_tier"]] += 1
        language_counts[entry["language_code"]]["vocabulary_entries"] += 1
        language_counts[entry["language_code"]]["senses"] += entry["sense_count"]
        for section, status in entry["coverage_status"].items():
            coverage_counts[section][status] += 1

    for path in sorted(DATA.rglob("*.json")):
        if path in {REGISTRY_PATH, STATISTICS_PATH}:
            continue
        document = load_json(path)
        if not isinstance(document, dict) or not isinstance(document.get("entity_type"), str):
            continue
        entity_type = document["entity_type"]
        entity_counts[entity_type] += 1
        if entity_type == "example":
            cefr = document.get("primary", {}).get("cefr")
            if isinstance(cefr, str):
                cefr_counts[cefr] += 1

    registry = {
        "registry_version": "1.0.0",
        "normalization": "Unicode NFKC, casefold, and collapsed whitespace",
        "identity_policy": (
            "Same language + normalized headword + lexical_identity_key is a duplicate. "
            "Use a distinct, editorially justified lexical_identity_key only for genuinely "
            "independent homographs."
        ),
        "entries": entries,
    }

    statistics = {
        "statistics_version": "1.0.0",
        "scope": "Generated from canonical JSON content under data/; registry and statistics files excluded.",
        "vocabulary_entries": len(entries),
        "unique_vocabulary_keys": len(duplicate_keys),
        "senses": sense_count,
        "word_forms": word_form_count,
        "content_entities_by_type": dict(sorted(entity_counts.items())),
        "examples_by_cefr": dict(sorted(cefr_counts.items())),
        "by_language": {
            language: dict(sorted(counts.items()))
            for language, counts in sorted(language_counts.items())
        },
        "by_lifecycle_status": dict(sorted(lifecycle_counts.items())),
        "by_production_status": dict(sorted(production_counts.items())),
        "by_priority_tier": dict(sorted(priority_counts.items())),
        "coverage_by_section": {
            section: dict(sorted(counts.items()))
            for section, counts in sorted(coverage_counts.items())
        },
        "note": "Counts describe repository records; they do not imply research verification or publication readiness.",
    }
    return registry, statistics


def render(document: dict[str, Any]) -> str:
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true",
                        help="fail if committed registry/statistics differ from generated data")
    args = parser.parse_args()

    try:
        registry, statistics = build_documents()
    except Exception as exc:
        print(f"Vocabulary index build failed: {exc}", file=sys.stderr)
        return 1

    expected = {
        REGISTRY_PATH: render(registry),
        STATISTICS_PATH: render(statistics),
    }
    failed = False
    for path, content in expected.items():
        if args.check:
            actual = path.read_text(encoding="utf-8") if path.exists() else ""
            if actual != content:
                print(f"Out of date: {path.relative_to(ROOT)}")
                import difflib
                diff = difflib.unified_diff(
                    actual.splitlines(), content.splitlines(),
                    fromfile=f"committed/{path.relative_to(ROOT)}",
                    tofile=f"generated/{path.relative_to(ROOT)}",
                    lineterm=""
                )
                for line in diff:
                    print(line)
                failed = True
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            print(f"Updated {path.relative_to(ROOT)}")

    if failed:
        print("Run: python tools/build_vocabulary_index.py")
        return 1
    if args.check:
        print(f"Vocabulary index is current: {len(registry['entries'])} entries.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
