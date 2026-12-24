#!/usr/bin/env python3
"""Generate draft Persian translations with disk-backed, resumable queue processing."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sqlite3
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Iterator

SYSTEM_PROMPT = """You are a professional English-to-Persian lexicographer.
Translate the supplied English lexical sense into concise, natural standard Persian.
Use the examples only to disambiguate this exact sense. Do not translate the headword
unless it is part of the gloss. Do not add explanations, alternatives, transliteration,
or facts absent from the source. Return only the Persian translation, with no quotes
or labels. If the sense is genuinely ambiguous, give the safest concise equivalent."""
PERSIAN_RE = __import__("re").compile(r"[\u0600-\u06FF]")


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSON") from exc
            if not isinstance(item, dict):
                raise ValueError(f"{path}:{line_no}: expected object")
            yield item


def build_prompt(task: dict[str, Any]) -> str:
    payload = {
        "headword": task.get("headword"),
        "part_of_speech": task.get("part_of_speech"),
        "sense_index": task.get("sense_index"),
        "english_glosses": task.get("source_glosses") or [],
        "usage_tags": task.get("source_tags") or [],
        "categories": task.get("source_categories") or [],
        "same_sense_examples": [
            {"text": x.get("text"), "translation": x.get("translation")}
            for x in (task.get("source_examples") or [])[:5] if isinstance(x, dict)
        ],
    }
    return "Translate this lexical sense into Persian. Context (JSON):\n" + json.dumps(
        payload, ensure_ascii=False, separators=(",", ":")
    )


def call_api(endpoint: str, api_key: str, model: str, task: dict[str, Any],
             timeout: int, max_tokens: int) -> str:
    body = json.dumps({
        "model": model, "temperature": 0, "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_prompt(task)},
        ],
    }).encode("utf-8")
    request = urllib.request.Request(
        endpoint.rstrip("/") + "/chat/completions", data=body,
        headers={"Authorization": "Bearer " + api_key, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        result = json.loads(response.read().decode("utf-8"))
    try:
        text = result["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("provider response missing choices[0].message.content") from exc
    if not isinstance(text, str) or not text.strip():
        raise ValueError("provider returned an empty translation")
    return text.strip()


def repair_jsonl_tail(path: Path) -> None:
    """Drop an incomplete final JSONL record left by an interrupted append."""
    if not path.exists() or path.stat().st_size == 0:
        return
    with path.open("rb+") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        handle.seek(-1, os.SEEK_END)
        if handle.read(1) == b"\\n":
            return
        position = size
        while position > 0:
            step = min(1024 * 1024, position)
            position -= step
            handle.seek(position)
            chunk = handle.read(step)
            newline = chunk.rfind(b"\\n")
            if newline >= 0:
                handle.truncate(position + newline + 1)
                handle.flush()
                os.fsync(handle.fileno())
                return
        handle.truncate(0)
        handle.flush()
        os.fsync(handle.fileno())


def load_database(connection: sqlite3.Connection, queue_path: Path,
                  output_path: Path) -> tuple[int, int]:
    connection.execute("CREATE TABLE tasks (task_id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    connection.execute("CREATE TABLE completed (task_id TEXT PRIMARY KEY)")
    queue_count = 0
    for task in read_jsonl(queue_path):
        task_id = task.get("task_id")
        if not isinstance(task_id, str) or not task_id:
            raise ValueError("queue has a missing or invalid task_id")
        try:
            connection.execute(
                "INSERT INTO tasks(task_id, payload) VALUES (?, ?)",
                (task_id, json.dumps(task, ensure_ascii=False, sort_keys=True)),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"queue has duplicate task_id: {task_id}") from exc
        queue_count += 1
        if queue_count % 5000 == 0:
            connection.commit()
    connection.commit()

    if output_path.exists():
        for line_no, row in enumerate(read_jsonl(output_path), 1):
            task_id = row.get("task_id")
            if not isinstance(task_id, str) or not task_id:
                raise ValueError(f"output line {line_no}: missing task_id")
            exists = connection.execute(
                "SELECT 1 FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
            if not exists:
                raise ValueError(f"output line {line_no}: unknown task_id {task_id}")
            try:
                connection.execute("INSERT INTO completed(task_id) VALUES (?)", (task_id,))
            except sqlite3.IntegrityError as exc:
                raise ValueError(f"output line {line_no}: duplicate task_id {task_id}") from exc
            if line_no % 5000 == 0:
                connection.commit()
    connection.commit()
    completed_count = connection.execute("SELECT COUNT(*) FROM completed").fetchone()[0]
    return queue_count, completed_count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", required=True)
    parser.add_argument("--output", required=True, help="JSONL draft submissions")
    parser.add_argument("--endpoint", default=os.getenv("ZABANI_LLM_BASE_URL", "https://api.openai.com/v1"))
    parser.add_argument("--model", default=os.getenv("ZABANI_LLM_MODEL", "gpt-4.1-mini"))
    parser.add_argument("--api-key-env", default="OPENAI_API_KEY")
    parser.add_argument("--max-tasks", type=int, default=0, help="0 processes all remaining tasks")
    parser.add_argument("--checkpoint-every", type=int, default=25)
    parser.add_argument("--requests-per-minute", type=float, default=30)
    parser.add_argument("--max-retries", type=int, default=5)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--max-tokens", type=int, default=160)
    parser.add_argument("--sleep", type=float, default=0)
    args = parser.parse_args()
    if args.max_tasks < 0 or args.checkpoint_every < 1 or args.requests_per_minute <= 0 or args.max_retries < 0:
        parser.error("max-tasks >=0, checkpoint-every >=1, requests-per-minute >0 and max-retries >=0 required")
    queue_path, output_path = Path(args.queue), Path(args.output)
    if not queue_path.is_file():
        parser.error("queue file does not exist")
    if queue_path.resolve() == output_path.resolve():
        parser.error("queue and output paths must be different")
    api_key = os.getenv(args.api_key_env)
    if not api_key:
        parser.error(f"missing API credential in environment variable {args.api_key_env}")
    if not args.endpoint.startswith("https://") and "localhost" not in args.endpoint and "127.0.0.1" not in args.endpoint:
        parser.error("endpoint must use HTTPS (HTTP is allowed only for localhost)")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    written = errors = attempted = 0
    interval = 60.0 / args.requests_per_minute
    last_request = 0.0
    repair_jsonl_tail(output_path)
    with tempfile.TemporaryDirectory(prefix="zabani-translation-") as tmp:
        db_path = Path(tmp) / "translation.sqlite3"
        with sqlite3.connect(db_path) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=FULL")
            queue_count, already_present = load_database(connection, queue_path, output_path)
            remaining = max(0, queue_count - already_present)
            limit = min(remaining, args.max_tasks) if args.max_tasks else remaining
            output_path.touch(exist_ok=True)
            task_cursor = connection.execute(
                "SELECT task_id, payload FROM tasks WHERE task_id NOT IN "
                "(SELECT task_id FROM completed) ORDER BY rowid"
            )
            with output_path.open("a", encoding="utf-8") as out:
                for task_id, payload in task_cursor:
                    if args.max_tasks and attempted >= args.max_tasks:
                        break
                    task = json.loads(payload)
                    attempted += 1
                    translation = None
                    for attempt in range(args.max_retries + 1):
                        wait = interval - (time.monotonic() - last_request)
                        if wait > 0:
                            time.sleep(wait)
                        try:
                            last_request = time.monotonic()
                            translation = call_api(
                                args.endpoint, api_key, args.model, task, args.timeout, args.max_tokens
                            )
                            if not PERSIAN_RE.search(translation):
                                raise ValueError("provider output contains no Persian-script characters")
                            break
                        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
                            if attempt >= args.max_retries:
                                errors += 1
                                print(json.dumps({"task_id": task_id, "error": str(exc)}, ensure_ascii=False))
                                break
                            time.sleep(min(2 ** attempt + random.random(), 60))
                    if translation is None:
                        continue
                    row = {
                        "task_id": task_id, "translation": translation,
                        "translation_status": "pending_review", "review_status": "pending_review",
                        "translator": "machine:" + args.model, "reviewer": None,
                        "translation_provenance": {
                            "provider_type": "openai_compatible_chat_completions",
                            "model": args.model, "prompt_version": "zabani-fa-lexical-v1",
                            "source_task_sha256": hashlib.sha256(
                                json.dumps(task, ensure_ascii=False, sort_keys=True).encode("utf-8")
                            ).hexdigest(),
                            "human_review_required": True,
                        },
                        "canonical_promotion": "blocked",
                    }
                    out.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
                    written += 1
                    if written % args.checkpoint_every == 0:
                        out.flush()
                        os.fsync(out.fileno())
                        connection.execute("INSERT INTO completed(task_id) VALUES (?)", (task_id,))
                        connection.commit()
                    else:
                        connection.execute("INSERT INTO completed(task_id) VALUES (?)", (task_id,))
                    if args.sleep:
                        time.sleep(args.sleep)
                out.flush()
                os.fsync(out.fileno())
                connection.commit()
            total_completed = connection.execute("SELECT COUNT(*) FROM completed").fetchone()[0]

    report = {
        "status": "draft_translation_run_review_required",
        "queue_tasks": queue_count, "already_present": already_present,
        "attempted_this_run": attempted, "drafts_written": written,
        "provider_errors": errors, "remaining_untranslated": queue_count - total_completed,
        "canonical_records_created": 0, "canonical_promotion": "blocked",
        "semantic_accuracy": "not_assessed",
        "queue_processing": "streamed_from_disk_backed_sqlite_index",
    }
    print(json.dumps(report, ensure_ascii=False))
    return 0 if errors == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
