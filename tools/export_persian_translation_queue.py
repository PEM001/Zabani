#!/usr/bin/env python3
"""Export grouped Wiktextract senses into attributable Persian translation-review tasks.

The exporter does not translate. Every task remains explicitly untranslated and
linked to its source sense, examples, source page, edition and license metadata.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any, Iterator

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

def stable_id(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]

def make_tasks(package: dict[str, Any]) -> list[dict[str, Any]]:
    senses = package.get("senses") or []
    tasks = package.get("translation_tasks") or []
    if len(senses) != len(tasks):
        raise ValueError(f"{package.get('headword')}: sense/task count mismatch")
    sources = package.get("source_records") or []
    pages = package.get("source_pages") or []
    output = []
    for task in tasks:
        index = task.get("sense_index")
        if not isinstance(index, int) or index < 1 or index > len(senses):
            raise ValueError(f"{package.get('headword')}: invalid sense_index {index!r}")
        sense = senses[index - 1]
        source_glosses = task.get("source_glosses") or sense.get("glosses") or []
        examples = sense.get("examples") or []
        source_tags = task.get("source_tags") or sense.get("tags") or []
        source_categories = sense.get("categories") or []
        score = int((package.get("metrics") or {}).get("evidence_coverage_score") or 0)
        # Editorial triage only; never a corpus-frequency or learner-level estimate.
        priority = score + min(len(examples), 5) * 2 + min(len(source_glosses), 3)
        task_id = str(task.get("task_id") or stable_id([package.get("candidate_id"), index, source_glosses]))
        output.append({
            "task_id": task_id,
            "batch_number": None,
            "headword": package.get("headword"),
            "normalized_headword": package.get("normalized_headword"),
            "part_of_speech": package.get("part_of_speech"),
            "source_edition": package.get("source_edition"),
            "candidate_id": package.get("candidate_id"),
            "sense_index": index,
            "source_glosses": source_glosses,
            "source_tags": source_tags,
            "source_categories": source_categories,
            "source_examples": examples,
            "source_pages": pages,
            "source_records": sources,
            "source_license_review": package.get("source_license_review"),
            "translation": None,
            "translation_status": "needs_translation",
            "review_status": "not_started",
            "translator": None,
            "reviewer": None,
            "editorial_priority_score": priority,
            "priority_score_kind": "editorial_triage_heuristic_not_frequency",
            "canonical_promotion": "blocked",
        })
    return output

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Grouped review-package JSONL")
    parser.add_argument("--jsonl", required=True, help="Output translation-task JSONL")
    parser.add_argument("--tsv", required=True, help="Output translator-friendly TSV")
    parser.add_argument("--manifest", required=True, help="Output manifest JSON")
    parser.add_argument("--tasks-per-batch", type=int, default=1000)
    parser.add_argument("--max-tasks", type=int, default=0, help="Optional cap; zero means all tasks")
    args = parser.parse_args()
    if args.tasks_per_batch < 1 or args.max_tasks < 0:
        parser.error("tasks-per-batch must be positive and max-tasks cannot be negative")
    source, jsonl_path, tsv_path, manifest_path = map(
        Path, (args.input, args.jsonl, args.tsv, args.manifest)
    )
    if not source.is_file():
        parser.error(f"input file does not exist: {source}")
    outputs = [jsonl_path, tsv_path, manifest_path]
    if len(set(outputs)) != 3 or any(p.exists() for p in outputs):
        parser.error("output paths must be distinct and must not already exist")
    for path in outputs:
        path.parent.mkdir(parents=True, exist_ok=True)

    tasks: list[dict[str, Any]] = []
    package_count = 0
    for package in read_jsonl(source):
        if package.get("record_type") != "wiktextract_grouped_review_package":
            raise ValueError(f"input row {package_count + 1}: unexpected record_type")
        package_count += 1
        tasks.extend(make_tasks(package))
    tasks.sort(key=lambda t: (
        -t["editorial_priority_score"],
        str(t.get("normalized_headword") or ""),
        str(t.get("part_of_speech") or ""),
        t["sense_index"],
        t["task_id"],
    ))
    if args.max_tasks:
        tasks = tasks[:args.max_tasks]
    for index, task in enumerate(tasks):
        task["batch_number"] = index // args.tasks_per_batch + 1

    try:
        with jsonl_path.open("x", encoding="utf-8") as jf, tsv_path.open(
            "x", encoding="utf-8", newline=""
        ) as tf:
            fields = [
                "batch_number", "task_id", "headword", "part_of_speech", "sense_index",
                "source_glosses", "source_tags", "source_categories", "source_examples",
                "source_pages", "source_license_review", "translation",
                "translation_status", "review_status", "translator", "reviewer",
                "editorial_priority_score", "priority_score_kind",
            ]
            writer = csv.DictWriter(tf, fieldnames=fields, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            for task in tasks:
                jf.write(json.dumps(task, ensure_ascii=False, sort_keys=True) + "\n")
                row = {key: task.get(key) for key in fields}
                for key in ("source_glosses", "source_tags", "source_categories", "source_examples", "source_pages"):
                    row[key] = json.dumps(row[key], ensure_ascii=False)
                writer.writerow(row)
        manifest = {
            "status": "translation_review_queue_ready_not_translated",
            "input_grouped_packages": package_count,
            "translation_tasks_exported": len(tasks),
            "tasks_per_batch": args.tasks_per_batch,
            "batch_count": (len(tasks) + args.tasks_per_batch - 1) // args.tasks_per_batch,
            "translation_values_filled": 0,
            "canonical_records_created": 0,
            "source_license_review_required": True,
            "priority_score_kind": "editorial_triage_heuristic_not_frequency",
            "ordering": "descending editorial evidence score, then normalized headword, POS, sense index, task ID",
            "outputs": {"jsonl": str(jsonl_path), "tsv": str(tsv_path)},
        }
        with manifest_path.open("x", encoding="utf-8") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print(json.dumps(manifest, ensure_ascii=False))
        return 0
    except Exception:
        for path in outputs:
            path.unlink(missing_ok=True)
        raise

if __name__ == "__main__":
    raise SystemExit(main())
