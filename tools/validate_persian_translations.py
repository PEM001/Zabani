#!/usr/bin/env python3
"""Validate sense-linked Persian translation submissions using disk-backed indexing."""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import tempfile
from pathlib import Path
from typing import Any, Iterator

PERSIAN_LETTERS = re.compile(r"[\u0600-\u06FF]")
PLACEHOLDER = re.compile(r"\[(?:translation|todo|tbd|insert|placeholder)[^\]]*\]", re.I)
ALLOWED_REVIEW = {"not_started", "pending_review", "approved", "rejected"}
ALLOWED_TRANSLATION = {"draft", "pending_review", "approved", "rejected"}
MAX_REPORTED_ISSUES = 1000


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


def validate_submission(row: dict[str, Any], queue_row: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if row.get("task_id") != queue_row.get("task_id"):
        errors.append("task_id_mismatch")
    translation = row.get("translation")
    if not isinstance(translation, str) or not translation.strip():
        errors.append("translation_missing")
        translation = ""
    if translation and not PERSIAN_LETTERS.search(translation):
        errors.append("translation_has_no_persian_script")
    if translation and PLACEHOLDER.search(translation):
        errors.append("translation_contains_placeholder")
    if translation and translation.strip() in {
        str(g).strip() for g in (queue_row.get("source_glosses") or [])
    }:
        errors.append("translation_copies_source_gloss")
    translator = row.get("translator")
    if not isinstance(translator, str) or not translator.strip():
        errors.append("translator_missing")
    translation_status = row.get("translation_status")
    if translation_status not in ALLOWED_TRANSLATION:
        errors.append("invalid_translation_status")
    review_status = row.get("review_status", "not_started")
    if review_status not in ALLOWED_REVIEW:
        errors.append("invalid_review_status")
    if review_status == "approved" or translation_status == "approved":
        reviewer = row.get("reviewer")
        if not isinstance(reviewer, str) or not reviewer.strip():
            errors.append("approval_requires_reviewer")
        if translation_status != "approved" or review_status != "approved":
            errors.append("approval_statuses_must_agree")
    if review_status == "approved" and translation_status == "approved":
        if not translation or not PERSIAN_LETTERS.search(translation):
            errors.append("approved_translation_not_valid")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", required=True, help="Original queue JSONL")
    parser.add_argument("--submissions", required=True, help="Translator submissions JSONL")
    parser.add_argument("--output", required=True, help="Validated review JSONL")
    parser.add_argument("--report", required=True, help="Validation report JSON")
    args = parser.parse_args()
    queue_path, submissions_path, output_path, report_path = map(
        Path, (args.queue, args.submissions, args.output, args.report)
    )
    if not queue_path.is_file() or not submissions_path.is_file():
        parser.error("queue and submissions must exist")
    resolved = {p.resolve() for p in (queue_path, submissions_path, output_path, report_path)}
    if len(resolved) != 4:
        parser.error("queue, submissions, output and report paths must be distinct")
    if output_path.exists() or report_path.exists():
        parser.error("output/report paths must not already exist")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    queue_count = submitted = accepted_count = approved = invalid_count = 0
    issues: list[dict[str, Any]] = []
    seen_count = 0
    try:
        with tempfile.TemporaryDirectory(prefix="zabani-translation-validation-") as tmp:
            db_path = Path(tmp) / "validation.sqlite3"
            with sqlite3.connect(db_path) as connection:
                connection.execute("PRAGMA journal_mode=WAL")
                connection.execute("CREATE TABLE queue (task_id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
                connection.execute("CREATE TABLE seen (task_id TEXT PRIMARY KEY)")
                for item in read_jsonl(queue_path):
                    task_id = item.get("task_id")
                    if not isinstance(task_id, str) or not task_id:
                        raise ValueError("queue contains a row without task_id")
                    try:
                        connection.execute(
                            "INSERT INTO queue(task_id, payload) VALUES (?, ?)",
                            (task_id, json.dumps(item, ensure_ascii=False, sort_keys=True)),
                        )
                    except sqlite3.IntegrityError as exc:
                        raise ValueError(f"duplicate task_id in queue: {task_id}") from exc
                    queue_count += 1
                    if queue_count % 5000 == 0:
                        connection.commit()
                connection.commit()

                with output_path.open("x", encoding="utf-8") as out:
                    for row in read_jsonl(submissions_path):
                        submitted += 1
                        task_id = row.get("task_id")
                        if not isinstance(task_id, str) or not task_id:
                            errors = ["task_id_missing"]
                            task_id = None
                            queue_row = None
                        else:
                            try:
                                connection.execute("INSERT INTO seen(task_id) VALUES (?)", (task_id,))
                            except sqlite3.IntegrityError:
                                errors = ["duplicate_submission"]
                                queue_row = None
                            else:
                                found = connection.execute(
                                    "SELECT payload FROM queue WHERE task_id = ?", (task_id,)
                                ).fetchone()
                                if found is None:
                                    errors = ["unknown_task_id"]
                                    queue_row = None
                                else:
                                    queue_row = json.loads(found[0])
                                    errors = validate_submission(row, queue_row)
                        if errors:
                            invalid_count += 1
                            if len(issues) < MAX_REPORTED_ISSUES:
                                issues.append({"line": submitted, "task_id": task_id, "errors": errors})
                            continue

                        result = dict(queue_row)
                        result.update({
                            "translation": row["translation"].strip(),
                            "translation_status": row["translation_status"],
                            "review_status": row.get("review_status", "not_started"),
                            "translator": row["translator"].strip(),
                            "reviewer": (row.get("reviewer") or "").strip() or None,
                            "translation_provenance": {
                                "submission_source": "human_translation_submission",
                                "semantic_quality_assessment": "requires_human_review",
                            },
                            "canonical_promotion": "blocked",
                        })
                        if result["translation_status"] == "approved" and result["review_status"] == "approved":
                            approved += 1
                        out.write(json.dumps(result, ensure_ascii=False, sort_keys=True) + "\n")
                        accepted_count += 1
                        if accepted_count % 5000 == 0:
                            out.flush()
                    out.flush()

                seen_count = connection.execute(
                    "SELECT COUNT(*) FROM seen s INNER JOIN queue q ON q.task_id = s.task_id"
                ).fetchone()[0]

        report = {
            "status": "validated_review_import_not_canonical",
            "queue_tasks": queue_count,
            "submission_rows": submitted,
            "accepted_submissions": accepted_count,
            "approved_translations": approved,
            "rejected_or_invalid_rows": invalid_count,
            "unsubmitted_tasks": queue_count - seen_count,
            "canonical_records_created": 0,
            "canonical_promotion": "blocked",
            "semantic_accuracy": "not_assessed_by_automated_validator",
            "issues": issues,
            "issues_truncated": invalid_count > len(issues),
            "issue_details_limit": MAX_REPORTED_ISSUES,
            "processing": "disk_backed_sqlite_index_and_streamed_jsonl",
        }
        with report_path.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except Exception:
        output_path.unlink(missing_ok=True)
        report_path.unlink(missing_ok=True)
        raise
    print(json.dumps(report, ensure_ascii=False))
    return 0 if invalid_count == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
