#!/usr/bin/env python3
"""Generate draft Persian translations through an OpenAI-compatible chat API.

The worker is opt-in, resumable and review-only. It never writes canonical data.
API credentials are read only from environment variables.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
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
        "model": model,
        "temperature": 0,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_prompt(task)},
        ],
    }).encode("utf-8")
    request = urllib.request.Request(
        endpoint.rstrip("/") + "/chat/completions",
        data=body,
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
    if args.max_tasks < 0 or args.checkpoint_every < 1 or args.requests_per_minute <= 0:
        parser.error("max-tasks must be >=0, checkpoint-every >=1 and requests-per-minute >0")
    queue_path, output_path = Path(args.queue), Path(args.output)
    if not queue_path.is_file():
        parser.error("queue file does not exist")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    api_key = os.getenv(args.api_key_env)
    if not api_key:
        parser.error(f"missing API credential in environment variable {args.api_key_env}")
    if not args.endpoint.startswith("https://") and "localhost" not in args.endpoint and "127.0.0.1" not in args.endpoint:
        parser.error("endpoint must use HTTPS (HTTP is allowed only for localhost)")
    queue: dict[str, dict[str, Any]] = {}
    for task in read_jsonl(queue_path):
        task_id = task.get("task_id")
        if not isinstance(task_id, str) or not task_id or task_id in queue:
            raise ValueError("queue has missing or duplicate task_id")
        queue[task_id] = task

    output_path.touch(exist_ok=True)
    completed: set[str] = set()
    with output_path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            task_id = row.get("task_id")
            if task_id not in queue or task_id in completed:
                raise ValueError(f"output line {line_no}: unknown or duplicate task_id")
            completed.add(task_id)

    pending = [task for task in queue.values() if task["task_id"] not in completed]
    if args.max_tasks:
        pending = pending[:args.max_tasks]
    interval = 60.0 / args.requests_per_minute
    last_request = 0.0
    written = 0
    errors = 0
    with output_path.open("a", encoding="utf-8") as out:
        for task in pending:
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
                        print(json.dumps({"task_id": task["task_id"], "error": str(exc)}, ensure_ascii=False))
                        break
                    retry_after = 2 ** attempt + random.random()
                    time.sleep(min(retry_after, 60))
            if translation is None:
                continue
            row = {
                "task_id": task["task_id"],
                "translation": translation,
                "translation_status": "pending_review",
                "review_status": "pending_review",
                "translator": "machine:" + args.model,
                "reviewer": None,
                "translation_provenance": {
                    "provider_type": "openai_compatible_chat_completions",
                    "model": args.model,
                    "prompt_version": "zabani-fa-lexical-v1",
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
            if args.sleep:
                time.sleep(args.sleep)
        out.flush()
        os.fsync(out.fileno())
    report = {
        "status": "draft_translation_run_review_required",
        "queue_tasks": len(queue),
        "already_present": len(completed),
        "attempted_this_run": len(pending),
        "drafts_written": written,
        "provider_errors": errors,
        "remaining_untranslated": len(queue) - len(completed) - written,
        "canonical_records_created": 0,
        "canonical_promotion": "blocked",
        "semantic_accuracy": "not_assessed",
    }
    print(json.dumps(report, ensure_ascii=False))
    return 0 if errors == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
