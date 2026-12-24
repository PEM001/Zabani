#!/usr/bin/env python3
"""Strict completeness audit for Zabani vocabulary entries.

This is intentionally stricter than JSON Schema validation. It prevents a structurally
valid seed record from being described as a completed learner-facing vocabulary dossier.
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB = ROOT / "data" / "vocabulary"
TERMINAL = {"complete", "not_applicable", "unavailable"}
GROUPS = {
    "identity_spelling", "meanings_senses", "translations", "pronunciation",
    "word_forms_inflections", "grammar_word_patterns",
    "examples_sentence_structure", "expressions_idioms", "phrasal_verbs",
    "collocations", "word_formation_compounds", "semantic_relations",
    "homophones_confusables", "usage_register", "regional_usage",
    "domain_specific_usage", "etymology_history", "culture_sensitive_usage",
    "common_mistakes", "learning_support",
}
PLACEHOLDERS = re.compile(
    r"\b(common noun referring to|common verb referring to|common adjective referring to|"
    r"common adverb referring to|TODO|TBD|lorem ipsum|draft seed|initial core entry only)\b",
    re.I,
)

def load(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)

def audit(path: Path) -> list[str]:
    doc = load(path)
    errors: list[str] = []
    label = path.relative_to(ROOT).as_posix()
    primary = doc.get("primary", {})
    senses = primary.get("senses", [])
    if not senses:
        errors.append("no senses")
    sense_ids = [sense.get("sense_id") for sense in senses]
    if len(sense_ids) != len(set(sense_ids)):
        errors.append("duplicate sense_id values")
    for i, sense in enumerate(senses, 1):
        prefix = f"sense[{i}]"
        definition = sense.get("definition", "")
        if len(definition.split()) < 5 or PLACEHOLDERS.search(definition):
            errors.append(f"{prefix}: definition is missing, too short, or templated")
        if not sense.get("translations"):
            errors.append(f"{prefix}: no translation")
        example_refs = sense.get("example_refs", [])
        if not example_refs:
            errors.append(f"{prefix}: no sense-linked examples")
        example_ids = [ref.get("id") for ref in example_refs]
        if len(example_ids) != len(set(example_ids)):
            errors.append(f"{prefix}: duplicate example references")
        policy = sense.get("example_policy", {})
        if policy and policy.get("actual_count") != len(example_refs):
            errors.append(f"{prefix}: example_policy.actual_count does not match unique example_refs")
        if "noun" in sense.get("part_of_speech", []) and sense.get("countability") in (None, "unknown"):
            errors.append(f"{prefix}: noun countability unresolved")
        if "verb" in sense.get("part_of_speech", []) and sense.get("transitivity") in (None, "unknown"):
            errors.append(f"{prefix}: verb transitivity unresolved")
        if "adjective" in sense.get("part_of_speech", []) and sense.get("comparability") in (None, "unknown"):
            errors.append(f"{prefix}: adjective comparability unresolved")
    details = doc.get("details", {})
    if not details.get("pronunciations"):
        errors.append("no pronunciation record")
    if not details.get("word_forms"):
        errors.append("no word forms or explicit not-applicable record")
    dossier = doc.get("vocabulary_dossier", {})
    groups = dossier.get("groups", [])
    ids = [g.get("group_id") for g in groups]
    if len(ids) != 20 or set(ids) != GROUPS:
        errors.append("dossier must contain the 20 unique groups")
    group_ids = [g.get("group_id") for g in groups]
    if len(group_ids) != len(set(group_ids)):
        errors.append("duplicate dossier group_id values")
    for group in groups:
        gid = group.get("group_id", "<missing>")
        if group.get("status") not in TERMINAL:
            errors.append(f"{gid}: status {group.get('status')!r} is not a terminal completion state")
        subs = group.get("subtopics", [])
        if not subs:
            errors.append(f"{gid}: no subtopic-level decisions")
        for sub in subs:
            if sub.get("status") not in TERMINAL:
                errors.append(f"{gid}/{sub.get('subtopic_id')}: subtopic not complete")
            if not sub.get("explanation", "").strip():
                errors.append(f"{gid}/{sub.get('subtopic_id')}: missing completion rationale")
    coverage = doc.get("coverage", {})
    if coverage.get("educational", {}).get("status") != "complete":
        errors.append("educational coverage is not complete")
    if coverage.get("research", {}).get("status") not in {"complete", "not_applicable"}:
        errors.append("research coverage is not complete or explicitly not_applicable")
    if coverage.get("publication_readiness", {}).get("status") != "complete":
        errors.append("publication readiness is not complete")
    if doc.get("provenance", {}).get("review", {}).get("review_status") not in {"approved", "reviewed"}:
        errors.append("editorial review is not approved")
    return [f"{label}: {e}" for e in errors]

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--paths", nargs="*", help="Optional vocabulary JSON paths, relative to repository root")
    args = parser.parse_args()
    paths = [ROOT / p for p in args.paths] if args.paths else sorted(
        p for p in VOCAB.rglob("*.json") if p.name not in {"manifest.json", "registry.json", "statistics.json"}
    )
    errors: list[str] = []
    checked = 0
    for path in paths:
        if not path.exists():
            errors.append(f"{path}: file not found")
            continue
        doc = load(path)
        if doc.get("entity_type") != "vocabulary_entry":
            continue
        checked += 1
        errors.extend(audit(path))
    if errors:
        print(f"Vocabulary completeness audit: {checked} entries checked; {len(errors)} blocking issues.")
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print(f"Vocabulary completeness audit passed: {checked} entries.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
