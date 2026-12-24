#!/usr/bin/env python3
"""Import source-backed lexical rows into a reviewable Zabani staging batch.

Input is UTF-8 TSV. This tool deliberately creates draft seed records only:
it never invents IPA, inflections, examples, frequency, etymology or coverage.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data" / "vocabulary" / "registry.json"
NAMESPACE = uuid.UUID("c4f6b3e8-0a6e-4d3d-9f8c-5f6e8d1a2b30")
POS = {
    "noun", "verb", "adjective", "adverb", "pronoun", "preposition",
    "conjunction", "determiner", "interjection", "auxiliary_verb",
    "modal_verb", "article", "other",
}
SOURCE_TYPES = {
    "dictionary", "corpus", "grammar_reference", "academic_publication",
    "publisher", "official_organization", "website", "editorial_research", "other",
}
GROUPS = [
    ("identity_spelling", "Identity & Spelling"),
    ("meanings_senses", "Meanings & Senses"),
    ("translations", "Translations"),
    ("pronunciation", "Pronunciation"),
    ("word_forms_inflections", "Word Forms & Inflections"),
    ("grammar_word_patterns", "Grammar & Word Patterns"),
    ("examples_sentence_structure", "Examples & Sentence Structure"),
    ("expressions_idioms", "Expressions & Idioms"),
    ("phrasal_verbs", "Phrasal Verbs"),
    ("collocations", "Collocations"),
    ("word_formation_compounds", "Word Formation & Compounds"),
    ("semantic_relations", "Semantic Relations"),
    ("homophones_confusables", "Homophones & Confusables"),
    ("usage_register", "Usage & Register"),
    ("regional_usage", "Regional Usage"),
    ("domain_specific_usage", "Domain-Specific Usage"),
    ("etymology_history", "Etymology & History"),
    ("culture_sensitive_usage", "Culture & Sensitive Usage"),
    ("common_mistakes", "Common Mistakes"),
    ("learning_support", "Learning Support"),
]
REQUIRED = {
    "headword", "part_of_speech", "definition", "fa_translation",
    "source_id", "source_type", "source_title", "source_url",
}

def norm(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())

def stable_id(kind: str, language: str, identity: str, value: str) -> str:
    key = f"zabani:{kind}:{language}:{identity}:{norm(value)}"
    return str(uuid.uuid5(NAMESPACE, key))

def read_existing(language: str) -> set[str]:
    keys: set[str] = set()
    if REGISTRY.exists():
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
        for item in data.get("entries", []):
            if item.get("language_code") == language:
                keys.add(item.get("duplicate_key", ""))
    return keys

def make_record(row: dict[str, str], language: str, now: str) -> dict[str, Any]:
    headword = row["headword"].strip()
    identity = (row.get("lexical_identity_key") or "default").strip() or "default"
    pos = row["part_of_speech"].strip()
    source_id = row["source_id"].strip()
    entry_id = stable_id("entry", language, identity, headword)
    sense_id = "sen-" + stable_id("sense", language, identity, headword).replace("-", "")
    source = {
        "source_id": source_id,
        "source_type": row["source_type"].strip(),
        "title": row["source_title"].strip(),
        "author_or_publisher": (row.get("source_publisher") or "").strip() or "Not supplied",
        "url": row["source_url"].strip(),
        "accessed_at": now,
        "notes": "Imported as source-backed seed metadata; claim-level editorial verification remains required."
    }
    sense = {
        "sense_id": sense_id,
        "display_order": 1,
        "part_of_speech": [pos],
        "definition": row["definition"].strip(),
        "translations": [{"language": "fa-IR", "text": row["fa_translation"].strip()}],
        "register": ["neutral"],
        "educational_priority": "unknown",
        "cefr_relevance": [],
        "source_ids": [source_id],
        "example_policy": {
            "target_count": 0,
            "actual_count": 0,
            "coverage_status": "not_started",
            "distribution": {"A1": 0, "A2": 0, "B1": 0, "B2": 0, "C1": 0, "C2": 0}
        },
        "example_refs": [],
        "notes": ["Single imported sense only; sense inventory must be expanded from authoritative references."]
    }
    if pos == "noun":
        sense["countability"] = "unknown"
    elif pos == "verb":
        sense["transitivity"] = "unknown"
    elif pos == "adjective":
        sense["comparability"] = "unknown"
    else:
        sense["countability"] = "not_applicable"
        sense["transitivity"] = "not_applicable"
        sense["comparability"] = "not_applicable"

    dossier = []
    for group_id, title in GROUPS:
        dossier.append({
            "group_id": group_id,
            "title": title,
            "purpose": "Track research and learner-facing coverage for this content area.",
            "status": "not_researched",
            "explanation": "No completeness claim is made by importing a headword and one sourced seed sense.",
            "subtopics": [{
                "subtopic_id": "initial_source_review",
                "title": "Initial source and coverage review",
                "status": "not_researched",
                "explanation": "Needs dedicated research and editorial work; this import does not complete this section."
            }],
            "content_refs": [],
            "source_ids": [source_id] if group_id in {"identity_spelling", "meanings_senses", "translations"} else []
        })

    return {
        "id": entry_id,
        "entity_type": "vocabulary_entry",
        "schema_version": "1.0.0",
        "content_version": 1,
        "lifecycle_status": "draft",
        "created_at": now,
        "updated_at": now,
        "language_context": {
            "target_language": language,
            "supported_explanation_languages": ["fa-IR"]
        },
        "provenance": {
            "created_by": "Zabani vocabulary ingestion pipeline",
            "sources": [source],
            "review": {
                "review_status": "not_reviewed",
                "notes": "Automated import only. Requires lexical, Persian, pronunciation and pedagogical review."
            }
        },
        "coverage": {
            "educational": {"status": "not_started", "notes": "Only one imported seed sense; no examples or teaching materials."},
            "research": {"status": "in_progress", "notes": "One source supplied by importer; independent source triangulation and claim review pending."},
            "publication_readiness": {"status": "not_started", "notes": "Not eligible for publication."}
        },
        "primary": {
            "headword": headword,
            "normalized_headword": norm(headword),
            "lexical_identity_key": identity,
            "entry_kind": "lexeme",
            "senses": [sense],
            "search_forms": [headword]
        },
        "details": {},
        "supplementary": {
            "editorial_notes": [
                "Generated by tools/ingest_vocabulary.py into a staging batch.",
                "No pronunciation, inflection, example, frequency, regional, historical or etymological data was inferred.",
                "Do not promote this record to a release dataset before review and enrichment."
            ]
        },
        "vocabulary_dossier": {
            "dossier_version": "1.0.0",
            "groups": dossier,
            "overall_notes": ["Automated staging record; all 20 dossier groups remain not_researched."]
        }
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="UTF-8 TSV with source-backed lexical rows")
    parser.add_argument("--output-dir", required=True, help="New or existing empty staging directory")
    parser.add_argument("--language", default="en", help="BCP 47 target language (default: en)")
    parser.add_argument("--allow-existing", action="store_true", help="Allow identities already present in canonical registry")
    args = parser.parse_args()

    source_path = Path(args.input)
    output = Path(args.output_dir)
    if not source_path.is_file():
        print(f"Input file not found: {source_path}", file=sys.stderr)
        return 2
    if output.exists() and any(output.iterdir()):
        print(f"Output directory is not empty: {output}", file=sys.stderr)
        return 2

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    existing = read_existing(args.language)
    seen: set[str] = set()
    records: list[dict[str, Any]] = []
    errors: list[str] = []

    with source_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        headers = set(reader.fieldnames or [])
        missing = REQUIRED - headers
        if missing:
            print("Missing TSV columns: " + ", ".join(sorted(missing)), file=sys.stderr)
            return 2
        for line, raw in enumerate(reader, start=2):
            row = {key: (value or "").strip() for key, value in raw.items() if key}
            label = f"line {line}"
            blanks = [key for key in REQUIRED if not row.get(key)]
            if blanks:
                errors.append(f"{label}: missing values for {', '.join(sorted(blanks))}")
                continue
            if row["part_of_speech"] not in POS:
                errors.append(f"{label}: unsupported part_of_speech {row['part_of_speech']!r}")
                continue
            if row["source_type"] not in SOURCE_TYPES:
                errors.append(f"{label}: unsupported source_type {row['source_type']!r}")
                continue
            parsed = urlparse(row["source_url"])
            if parsed.scheme != "https" or not parsed.netloc:
                errors.append(f"{label}: source_url must be an absolute HTTPS URL")
                continue
            identity = row.get("lexical_identity_key") or "default"
            duplicate_key = f"{args.language}:{norm(row['headword'])}:{identity}"
            if duplicate_key in seen:
                errors.append(f"{label}: duplicate identity in input: {duplicate_key}")
                continue
            if duplicate_key in existing and not args.allow_existing:
                errors.append(f"{label}: identity already exists in canonical registry: {duplicate_key}")
                continue
            seen.add(duplicate_key)
            records.append(make_record(row, args.language, now))

    if errors:
        print(f"Import rejected: {len(errors)} issue(s); no files written.", file=sys.stderr)
        for error in errors:
            print("ERROR: " + error, file=sys.stderr)
        return 1
    if not records:
        print("No data rows found; no files written.", file=sys.stderr)
        return 1

    output.mkdir(parents=True, exist_ok=True)
    manifest_records = []
    for record in records:
        path = f"{record['id']}.json"
        (output / path).write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        manifest_records.append({
            "id": record["id"], "entity_type": "vocabulary_entry",
            "headword": record["primary"]["headword"], "path": path
        })
    manifest = {
        "manifest_version": "1.0.0",
        "batch_id": str(uuid.uuid5(NAMESPACE, f"zabani:batch:{args.language}:{source_path.name}:{len(records)}")),
        "target_language": args.language,
        "created_at": now,
        "status": "staging_not_for_publication",
        "record_count": len(records),
        "records": manifest_records,
        "notes": [
            "This is a staging import, not a publication-ready vocabulary batch.",
            "Every imported record contains one source-attributed seed sense only.",
            "All 20 dossier groups remain not_researched until researched and reviewed."
        ]
    }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Staged {len(records)} unique {args.language} vocabulary entries in {output}.")
    print("No canonical data, registry, statistics or pilot manifest was modified.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
