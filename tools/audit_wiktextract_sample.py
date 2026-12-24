#!/usr/bin/env python3
"""Assert integrity of a live Wiktextract sample run."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

def read_jsonl(path: Path):
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as exc:
                    raise SystemExit(f"{path}:{line_no}: invalid JSON: {exc}")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", required=True)
    parser.add_argument("--packages", required=True)
    parser.add_argument("--summary", required=True)
    parser.add_argument("--expected-candidates", type=int, default=1000)
    args = parser.parse_args()
    candidates = list(read_jsonl(Path(args.candidates)))
    packages = list(read_jsonl(Path(args.packages)))
    summary = json.loads(Path(args.summary).read_text(encoding="utf-8"))
    errors = []
    if len(candidates) != args.expected_candidates:
        errors.append(f"expected {args.expected_candidates} candidates, got {len(candidates)}")
    if not packages:
        errors.append("no grouped review packages were produced")
    if summary.get("input_candidate_rows") != len(candidates):
        errors.append("summary candidate count does not match candidate file")
    if summary.get("grouped_lexical_identities") != len(packages):
        errors.append("summary package count does not match package file")
    if any(p.get("canonical_promotion") != "blocked" for p in packages):
        errors.append("a review package is not promotion-blocked")
    if any(task.get("persian_translation") is not None or task.get("status") != "needs_translation"
           for p in packages for task in p.get("translation_tasks", [])):
        errors.append("translation queue contains a non-empty or non-pending translation")
    if any(not p.get("source_records") or not p.get("source_license_review")
           for p in packages):
        errors.append("one or more packages are missing source/license provenance")
    if any(p.get("source_edition") != "simplewiktionary" for p in packages):
        errors.append("sample contains an unexpected source edition")
    if errors:
        raise SystemExit("\n".join(errors))
    report = {
        "sample_dataset": "Kaikki.org Simple English Wiktionary raw Wiktextract JSONL",
        "source_edition": "simplewiktionary",
        "candidate_rows": len(candidates),
        "grouped_lexical_identities": len(packages),
        "senses": sum(p["metrics"]["distinct_senses"] for p in packages),
        "translation_tasks": sum(len(p["translation_tasks"]) for p in packages),
        "canonical_records_created": 0,
        "translations_fabricated": 0,
        "status": "passed_live_source_smoke_test_review_only",
        "caveat": "Simple English Wiktionary edition; not a representative sample of the full English Wiktionary edition.",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

if __name__ == "__main__":
    # report path is required separately so the workflow can retain it as an artifact.
    import sys
    if "--report" not in sys.argv:
        sys.argv.extend(["--report", "build/staging/wiktextract-live-report.json"])
    main()
