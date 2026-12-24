#!/usr/bin/env python3
"""Aggregate raw Wiktextract candidates into reviewable lexical dossiers.

This tool groups senses by lexical identity (headword, POS, edition, etymology
number), deduplicates source payloads, and creates explicit Persian translation
tasks. It never writes canonical vocabulary data or invents translations.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterator

def norm(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())

def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSON: {exc}") from exc
            if not isinstance(value, dict):
                raise ValueError(f"{path}:{line_no}: expected a JSON object")
            yield value

def stable_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

def fingerprint(value: Any) -> str:
    return hashlib.sha256(stable_json(value).encode("utf-8")).hexdigest()

def lexical_key(row: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        str(row.get("source_edition") or "unknown"),
        norm(str(row.get("headword") or "")),
        str(row.get("part_of_speech") or "other"),
        str(row.get("etymology_number") or "1"),
    )

def unique_extend(target: list[Any], values: Any) -> None:
    if not isinstance(values, list):
        return
    seen = {stable_json(x) for x in target}
    for value in values:
        marker = stable_json(value)
        if marker not in seen:
            target.append(value)
            seen.add(marker)

def make_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    first = rows[0]
    senses: list[dict[str, Any]] = []
    sense_keys: set[str] = set()
    pronunciations: list[dict[str, Any]] = []
    forms: list[dict[str, Any]] = []
    examples_count = 0
    relations: dict[str, list[str]] = defaultdict(list)
    categories: list[str] = []
    tags: list[str] = []
    source_records = []
    for row in rows:
        source_records.append({
            "source_dataset": row.get("source_dataset"),
            "source_dataset_url": row.get("source_dataset_url"),
            "source_license": row.get("source_license"),
            "attribution_notice": row.get("attribution_notice"),
            "source_page": row.get("source_page"),
            "source_revision": row.get("source_revision"),
        })
        for sense in row.get("senses", []) or []:
            if not isinstance(sense, dict):
                continue
            marker = fingerprint(sense)
            if marker not in sense_keys:
                sense_keys.add(marker)
                senses.append(sense)
                examples_count += len(sense.get("examples", []) or [])
        unique_extend(pronunciations, row.get("pronunciations"))
        unique_extend(forms, row.get("forms"))
        unique_extend(categories, row.get("categories"))
        unique_extend(tags, row.get("tags"))
        rel = row.get("relations") or {}
        if isinstance(rel, dict):
            for relation, values in rel.items():
                unique_extend(relations[relation], values)
    unique_sources = []
    source_seen = set()
    for source in source_records:
        marker = stable_json(source)
        if marker not in source_seen:
            unique_sources.append(source)
            source_seen.add(marker)
    tasks = []
    for index, sense in enumerate(senses, 1):
        tasks.append({
            "task_id": fingerprint([lexical_key(first), sense])[:20],
            "sense_index": index,
            "source_glosses": sense.get("glosses", []),
            "source_tags": sense.get("tags", []),
            "persian_translation": None,
            "status": "needs_translation",
            "review_required": True,
            "instructions": "Translate this specific sense into natural Persian; preserve distinctions and add evidence/reviewer attribution. Do not infer from headword alone.",
        })
    # This is an evidence-coverage heuristic, emphatically not corpus frequency.
    evidence_score = (
        min(len(senses), 8) * 3
        + min(examples_count, 10) * 2
        + min(len(forms), 8)
        + min(len(pronunciations), 4)
        + min(sum(len(v) for v in relations.values()), 8)
        + (2 if first.get("etymology") else 0)
    )
    group_id = fingerprint(lexical_key(first))[:24]
    return {
        "review_package_version": "1.0.0",
        "record_type": "wiktextract_grouped_review_package",
        "candidate_id": group_id,
        "headword": first.get("headword"),
        "normalized_headword": norm(str(first.get("headword") or "")),
        "language_code": "en",
        "part_of_speech": first.get("part_of_speech"),
        "wiktionary_pos": first.get("wiktionary_pos"),
        "source_edition": first.get("source_edition"),
        "etymology_number": first.get("etymology_number") or None,
        "source_pages": sorted({r.get("source_page") for r in rows if r.get("source_page")}),
        "source_records": unique_sources,
        "source_license_review": "required_before_redistribution_or_canonical_promotion",
        "senses": senses,
        "translation_tasks": tasks,
        "pronunciations": pronunciations,
        "forms": forms,
        "relations": dict(relations),
        "etymology": first.get("etymology"),
        "categories": categories,
        "tags": tags,
        "metrics": {
            "source_rows_merged": len(rows),
            "distinct_senses": len(senses),
            "source_examples": examples_count,
            "forms": len(forms),
            "pronunciations": len(pronunciations),
            "relation_targets": sum(len(v) for v in relations.values()),
            "evidence_coverage_score": evidence_score,
            "score_kind": "editorial_triage_heuristic_not_frequency",
        },
        "editorial_status": "awaiting_lexical_and_source_review",
        "persian_translation_status": "needs_translation",
        "canonical_promotion": "blocked",
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Candidate JSONL from import_wiktextract.py")
    parser.add_argument("--output", required=True, help="Grouped review-package JSONL")
    parser.add_argument("--summary", required=True, help="Summary JSON")
    args = parser.parse_args()
    source, output, summary = Path(args.input), Path(args.output), Path(args.summary)
    if not source.is_file():
        parser.error(f"input file does not exist: {source}")
    if output.exists() or summary.exists():
        parser.error("refusing to overwrite an existing output or summary")
    groups: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    scanned = 0
    for row in read_jsonl(source):
        if row.get("record_type") != "wiktextract_lexical_candidate":
            raise ValueError(f"row {scanned + 1}: unexpected record_type")
        if not row.get("headword") or not row.get("normalized_headword"):
            raise ValueError(f"row {scanned + 1}: missing lexical identity")
        groups[lexical_key(row)].append(row)
        scanned += 1
    packages = [make_group(rows) for _, rows in sorted(groups.items())]
    packages.sort(key=lambda item: (-item["metrics"]["evidence_coverage_score"], item["normalized_headword"], item["part_of_speech"], item["candidate_id"]))
    output.parent.mkdir(parents=True, exist_ok=True)
    summary.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output.open("x", encoding="utf-8") as handle:
            for package in packages:
                handle.write(json.dumps(package, ensure_ascii=False, separators=(",", ":")) + "\n")
        totals = {
            "input_candidate_rows": scanned,
            "grouped_lexical_identities": len(packages),
            "source_senses": sum(p["metrics"]["distinct_senses"] for p in packages),
            "translation_tasks": sum(len(p["translation_tasks"]) for p in packages),
            "source_examples": sum(p["metrics"]["source_examples"] for p in packages),
            "canonical_records_created": 0,
            "frequency_ranks_assigned": 0,
            "translation_policy": "no_machine_or_human translation supplied by this tool; all tasks remain open",
            "priority_policy": "evidence coverage heuristic only; not a frequency estimate",
            "status": "review_only_not_canonical",
            "output_file": str(output),
        }
        with summary.open("x", encoding="utf-8") as handle:
            json.dump(totals, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except Exception:
        output.unlink(missing_ok=True)
        summary.unlink(missing_ok=True)
        raise
    print(json.dumps(totals, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
