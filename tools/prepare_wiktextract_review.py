#!/usr/bin/env python3
"""Aggregate raw Wiktextract candidates into reviewable dossiers with disk-backed grouping.

This tool groups senses by lexical identity (headword, POS, edition, etymology
number), deduplicates source payloads, and creates explicit Persian translation
tasks. It never writes canonical vocabulary data or invents translations.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import tempfile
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
    parser.add_argument("--work-db", help="Optional SQLite work database path; otherwise a temporary on-disk database is used")
    args = parser.parse_args()
    source, output, summary = Path(args.input), Path(args.output), Path(args.summary)
    if not source.is_file():
        parser.error(f"input file does not exist: {source}")
    if output.exists() or summary.exists():
        parser.error("refusing to overwrite an existing output or summary")
    if args.work_db and Path(args.work_db).exists():
        parser.error("refusing to overwrite an existing work database")

    output.parent.mkdir(parents=True, exist_ok=True)
    summary.parent.mkdir(parents=True, exist_ok=True)
    temporary = tempfile.TemporaryDirectory(prefix="zabani-wiktextract-") if not args.work_db else None
    db_path = Path(args.work_db) if args.work_db else Path(temporary.name) / "review.sqlite3"
    scanned = 0
    try:
        with sqlite3.connect(db_path) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            db.execute("""CREATE TABLE candidates (
                edition TEXT NOT NULL, headword TEXT NOT NULL, pos TEXT NOT NULL,
                etymology TEXT NOT NULL, payload TEXT NOT NULL)""")
            db.execute("""CREATE TABLE packages (
                score INTEGER NOT NULL, normalized TEXT NOT NULL, pos TEXT NOT NULL,
                candidate_id TEXT NOT NULL, payload TEXT NOT NULL)""")
            insert = "INSERT INTO candidates VALUES (?, ?, ?, ?, ?)"
            batch = []
            for row in read_jsonl(source):
                if row.get("record_type") != "wiktextract_lexical_candidate":
                    raise ValueError(f"row {scanned + 1}: unexpected record_type")
                if not row.get("headword") or not row.get("normalized_headword"):
                    raise ValueError(f"row {scanned + 1}: missing lexical identity")
                batch.append((*lexical_key(row), stable_json(row)))
                scanned += 1
                if len(batch) >= 1000:
                    db.executemany(insert, batch)
                    batch.clear()
            if batch:
                db.executemany(insert, batch)
            db.execute("CREATE INDEX candidate_identity ON candidates(edition, headword, pos, etymology)")
            identity_query = """SELECT edition, headword, pos, etymology
                                FROM candidates GROUP BY edition, headword, pos, etymology
                                ORDER BY edition, headword, pos, etymology"""
            identity_count = 0
            for key in db.execute(identity_query):
                rows = [json.loads(item[0]) for item in db.execute(
                    """SELECT payload FROM candidates
                       WHERE edition=? AND headword=? AND pos=? AND etymology=?
                       ORDER BY rowid""", key)]
                package = make_group(rows)
                metrics = package["metrics"]
                db.execute("INSERT INTO packages VALUES (?, ?, ?, ?, ?)", (
                    metrics["evidence_coverage_score"], package["normalized_headword"],
                    str(package["part_of_speech"] or ""), package["candidate_id"],
                    stable_json(package)))
                identity_count += 1
                if identity_count % 1000 == 0:
                    db.commit()
            db.commit()
            totals = {
                "input_candidate_rows": scanned,
                "grouped_lexical_identities": identity_count,
                "source_senses": db.execute("SELECT COALESCE(SUM(json_extract(payload, '$.metrics.distinct_senses')), 0) FROM packages").fetchone()[0],
                "translation_tasks": db.execute("SELECT COALESCE(SUM(json_array_length(json_extract(payload, '$.translation_tasks'))), 0) FROM packages").fetchone()[0],
                "source_examples": db.execute("SELECT COALESCE(SUM(json_extract(payload, '$.metrics.source_examples')), 0) FROM packages").fetchone()[0],
                "canonical_records_created": 0,
                "frequency_ranks_assigned": 0,
                "translation_policy": "no machine_or_human translation supplied by this tool; all tasks remain open",
                "priority_policy": "evidence coverage heuristic only; not a frequency estimate",
                "status": "review_only_not_canonical",
                "output_file": str(output),
                "grouping_engine": "sqlite_disk_backed_one_lexical_identity_at_a_time",
            }
            with output.open("x", encoding="utf-8") as handle:
                cursor = db.execute("""SELECT payload FROM packages
                    ORDER BY score DESC, normalized ASC, pos ASC, candidate_id ASC""")
                for (payload,) in cursor:
                    handle.write(payload + "\\n")
            with summary.open("x", encoding="utf-8") as handle:
                json.dump(totals, handle, ensure_ascii=False, indent=2)
                handle.write("\\n")
        print(json.dumps(totals, ensure_ascii=False))
        return 0
    except Exception:
        output.unlink(missing_ok=True)
        summary.unlink(missing_ok=True)
        raise
    finally:
        if temporary:
            temporary.cleanup()

if __name__ == "__main__":
    raise SystemExit(main())
