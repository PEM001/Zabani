#!/usr/bin/env python3
"""Validate Zabani JSON schemas and canonical content records."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"
DATA_DIR = ROOT / "data"

REQUIRED_VOCABULARY_DOSSIER_GROUPS = {
    "identity_spelling", "meanings_senses", "translations", "pronunciation",
    "word_forms_inflections", "grammar_word_patterns",
    "examples_sentence_structure", "expressions_idioms", "phrasal_verbs",
    "collocations", "word_formation_compounds", "semantic_relations",
    "homophones_confusables", "usage_register", "regional_usage",
    "domain_specific_usage", "etymology_history", "culture_sensitive_usage",
    "common_mistakes", "learning_support",
}

ENTITY_SCHEMAS = {
    "vocabulary_entry": "vocabulary/vocabulary-entry.schema.json",
    "example": "content/example.schema.json",
    "idiom": "content/expression.schema.json",
    "common_expression": "content/expression.schema.json",
    "collocation": "content/expression.schema.json",
    "phrasal_verb": "content/expression.schema.json",
    "proverb": "content/expression.schema.json",
    "fixed_phrase": "content/expression.schema.json",
    "conversational_expression": "content/expression.schema.json",
    "grammar_concept": "content/grammar-concept.schema.json",
    "common_mistake": "content/common-mistake.schema.json",
    "exercise_set": "content/exercise.schema.json",
    "exercise_question": "content/exercise.schema.json",
    "assessment": "content/exercise.schema.json",
    "book": "content/library-item.schema.json",
    "story": "content/library-item.schema.json",
    "article": "content/library-item.schema.json",
    "podcast": "content/library-item.schema.json",
    "film": "content/library-item.schema.json",
    "video": "content/library-item.schema.json",
    "transcript": "content/library-item.schema.json",
    "free_text": "content/library-item.schema.json",
    "learning_program": "content/learning-structure.schema.json",
    "learning_path": "content/learning-structure.schema.json",
    "lesson": "content/learning-structure.schema.json",
    "lesson_section": "content/learning-structure.schema.json",
    "word_form": "content/word-form.schema.json",
    "inflection_rule": "content/word-form.schema.json",
}

def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)

def main() -> int:
    errors: list[str] = []
    schema_docs: dict[str, dict[str, Any]] = {}

    for path in sorted(SCHEMA_DIR.rglob("*.schema.json")):
        try:
            schema = load_json(path)
            Draft202012Validator.check_schema(schema)
            schema_id = schema.get("$id")
            if not schema_id:
                errors.append(f"{path.relative_to(ROOT)}: missing $id")
                continue
            schema_docs[schema_id] = schema
        except Exception as exc:  # report all malformed schemas in one run
            errors.append(f"{path.relative_to(ROOT)}: invalid schema: {exc}")

    registry = Registry()
    for schema_id, schema in schema_docs.items():
        registry = registry.with_resource(
            schema_id, Resource.from_contents(schema)
        )

    validators: dict[str, Draft202012Validator] = {}
    for entity_type, relative_path in ENTITY_SCHEMAS.items():
        path = SCHEMA_DIR / relative_path
        try:
            schema = load_json(path)
            validators[entity_type] = Draft202012Validator(
                schema,
                registry=registry,
                format_checker=FormatChecker(),
            )
        except Exception as exc:
            errors.append(f"{relative_path}: could not prepare validator: {exc}")

    records: list[tuple[Path, dict[str, Any]]] = []
    ids: dict[str, Path] = {}
    senses_by_entry: dict[str, set[str]] = {}

    for path in sorted(DATA_DIR.rglob("*.json")):
        try:
            document = load_json(path)
        except Exception as exc:
            errors.append(f"{path.relative_to(ROOT)}: invalid JSON: {exc}")
            continue

        if not isinstance(document, dict) or "entity_type" not in document:
            # Manifests and indexes are not content entities.
            continue

        entity_type = document["entity_type"]
        validator = validators.get(entity_type)
        if validator is None:
            errors.append(
                f"{path.relative_to(ROOT)}: no schema registered for entity_type={entity_type!r}"
            )
            continue

        for issue in validator.iter_errors(document):
            location = ".".join(str(part) for part in issue.absolute_path)
            errors.append(
                f"{path.relative_to(ROOT)}:{location or '<root>'}: {issue.message}"
            )

        entity_id = document.get("id")
        if isinstance(entity_id, str):
            if entity_id in ids:
                errors.append(
                    f"duplicate id {entity_id!r}: {ids[entity_id]} and {path.relative_to(ROOT)}"
                )
            else:
                ids[entity_id] = path
        records.append((path, document))
        if entity_type == "vocabulary_entry":
            senses_by_entry[entity_id] = {
                sense.get("sense_id")
                for sense in document.get("primary", {}).get("senses", [])
                if isinstance(sense, dict) and isinstance(sense.get("sense_id"), str)
            }
            dossier = document.get("vocabulary_dossier")
            if dossier is not None:
                groups = dossier.get("groups", []) if isinstance(dossier, dict) else []
                group_ids = [
                    group.get("group_id")
                    for group in groups
                    if isinstance(group, dict)
                ]
                if len(group_ids) != 20 or set(group_ids) != REQUIRED_VOCABULARY_DOSSIER_GROUPS:
                    missing = sorted(REQUIRED_VOCABULARY_DOSSIER_GROUPS - set(group_ids))
                    unexpected = sorted(set(group_ids) - REQUIRED_VOCABULARY_DOSSIER_GROUPS)
                    errors.append(
                        f"{path.relative_to(ROOT)}: vocabulary dossier must contain each of "
                        f"the 20 reference groups exactly once; missing={missing}, "
                        f"unexpected={unexpected}, total={len(group_ids)}"
                    )

    # Resolve explicit entity references across the canonical data tree.
    for path, document in records:
        for ref in walk_entity_refs(document):
            target_id = ref["id"]
            if target_id not in ids:
                errors.append(
                    f"{path.relative_to(ROOT)}: unresolved reference "
                    f"{ref.get('entity_type')}:{target_id}"
                )

    for path, document in records:
        for sense_ref in walk_sense_refs(document):
            entry_id = sense_ref["entry_id"]
            sense_id = sense_ref["sense_id"]
            if entry_id not in senses_by_entry or sense_id not in senses_by_entry[entry_id]:
                errors.append(
                    f"{path.relative_to(ROOT)}: unresolved sense reference "
                    f"{entry_id}:{sense_id}"
                )

    if errors:
        print(f"Validation failed with {len(errors)} issue(s):")
        for error in errors:
            print(f"- {error}")
        return 1

    print(
        f"Validation passed: {len(schema_docs)} schema(s), "
        f"{len(records)} content record(s), {len(ids)} unique ID(s)."
    )
    return 0

def walk_sense_refs(value: Any):
    if isinstance(value, dict):
        if isinstance(value.get("entry_id"), str) and isinstance(value.get("sense_id"), str):
            yield value
        for child in value.values():
            yield from walk_sense_refs(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_sense_refs(child)

def walk_entity_refs(value: Any):
    if isinstance(value, dict):
        if isinstance(value.get("entity_type"), str) and isinstance(value.get("id"), str):
            yield value
        for child in value.values():
            yield from walk_entity_refs(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_entity_refs(child)

if __name__ == "__main__":
    sys.exit(main())
