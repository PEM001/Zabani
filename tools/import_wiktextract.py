#!/usr/bin/env python3
"""Stream Wiktextract JSONL into attributed, review-only lexical candidates.

This adapter preserves source attribution and source-license metadata. It does
not promote imported material into Zabani's canonical vocabulary collection.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import os
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Iterator, TextIO
from urllib.parse import quote

SOURCE_NAME = "Wiktionary via Wiktextract / Kaikki.org"
SOURCE_URL = "https://kaikki.org/dictionary/rawdata.html"
EDITION_CONFIG = {
    "enwiktionary": ("https://kaikki.org/dictionary/rawdata.html", "https://en.wiktionary.org/wiki/"),
    "simplewiktionary": ("https://kaikki.org/simplewiktionary/rawdata.html", "https://simple.wiktionary.org/wiki/"),
}
SOURCE_LICENSE = "CC BY-SA 4.0 (Wiktionary text; verify applicable terms for each source contribution)"
ATTRIBUTION = (
    "Derived from Wiktionary content extracted by Wiktextract. "
    "Wiktionary contributors retain attribution; downstream reuse must preserve "
    "the applicable share-alike and attribution obligations."
)
POS_MAP = {
    "noun": "noun", "verb": "verb", "adj": "adjective", "adjective": "adjective",
    "adv": "adverb", "adverb": "adverb", "pron": "pronoun", "pronoun": "pronoun",
    "prep": "preposition", "preposition": "preposition", "conj": "conjunction",
    "conjunction": "conjunction", "det": "determiner", "determiner": "determiner",
    "intj": "interjection", "interjection": "interjection", "particle": "other",
    "num": "other", "numeral": "other", "article": "article",
}

def norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

def iter_rows(path: Path) -> Iterator[dict[str, Any]]:
    opener = gzip.open if path.suffix.lower() == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSON: {exc}") from exc
            if isinstance(value, dict):
                yield value

def clean_strings(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    result = []
    for value in values:
        if isinstance(value, str) and value.strip():
            result.append(value.strip())
        elif isinstance(value, dict):
            for key in ("text", "word", "form", "name"):
                item = value.get(key)
                if isinstance(item, str) and item.strip():
                    result.append(item.strip())
                    break
    return list(dict.fromkeys(result))

def extract_senses(row: dict[str, Any]) -> list[dict[str, Any]]:
    senses = []
    for index, sense in enumerate(row.get("senses", []) or [], 1):
        if not isinstance(sense, dict):
            continue
        glosses = clean_strings(sense.get("glosses") or sense.get("raw_glosses"))
        if not glosses:
            continue
        examples = []
        for example in sense.get("examples", []) or []:
            if not isinstance(example, dict):
                continue
            text = example.get("text") or example.get("english")
            if isinstance(text, str) and text.strip():
                examples.append({
                    "text": text.strip(),
                    "translation": example.get("translation") if isinstance(example.get("translation"), str) else None,
                    "ref": example.get("ref") if isinstance(example.get("ref"), str) else None,
                })
        senses.append({
            "source_sense_order": index,
            "glosses": glosses,
            "tags": clean_strings(sense.get("tags")),
            "categories": clean_strings(sense.get("categories")),
            "examples": examples,
            "raw_tags": clean_strings(sense.get("raw_tags")),
        })
    return senses

def extract_pronunciations(row: dict[str, Any]) -> list[dict[str, Any]]:
    output = []
    for sound in row.get("sounds", []) or []:
        if not isinstance(sound, dict):
            continue
        ipa = sound.get("ipa")
        if not isinstance(ipa, str) or not ipa.strip():
            continue
        output.append({
            "ipa": ipa.strip(),
            "tags": clean_strings(sound.get("tags")),
            "raw_tags": clean_strings(sound.get("raw_tags")),
            "audio": sound.get("audio") if isinstance(sound.get("audio"), str) else None,
            "ogg_url": sound.get("ogg_url") if isinstance(sound.get("ogg_url"), str) else None,
            "mp3_url": sound.get("mp3_url") if isinstance(sound.get("mp3_url"), str) else None,
        })
    return output

def extract_forms(row: dict[str, Any]) -> list[dict[str, Any]]:
    output = []
    for form in row.get("forms", []) or []:
        if not isinstance(form, dict):
            continue
        value = form.get("form")
        if isinstance(value, str) and value.strip():
            output.append({
                "form": value.strip(),
                "tags": clean_strings(form.get("tags")),
                "raw_tags": clean_strings(form.get("raw_tags")),
            })
    return output

def extract_relations(row: dict[str, Any]) -> dict[str, list[str]]:
    result = {}
    for key in ("synonyms", "antonyms", "hypernyms", "hyponyms", "holonyms",
                "meronyms", "derived", "related", "coordinate_terms"):
        values = []
        for item in row.get(key, []) or []:
            if isinstance(item, str):
                values.append(item)
            elif isinstance(item, dict):
                word = item.get("word")
                if isinstance(word, str):
                    values.append(word)
        if values:
            result[key] = list(dict.fromkeys(values))
    return result

def make_candidate(row: dict[str, Any], source_edition: str) -> dict[str, Any] | None:
    word = row.get("word")
    if not isinstance(word, str) or not word.strip():
        return None
    if row.get("lang_code") != "en" and row.get("lang") != "English":
        return None
    pos_raw = str(row.get("pos") or "").lower()
    pos = POS_MAP.get(pos_raw)
    if not pos:
        return None
    headword = word.strip()
    senses = extract_senses(row)
    if not senses:
        return None
    source_url, wiki_page_base = EDITION_CONFIG.get(
        source_edition, (SOURCE_URL, "https://en.wiktionary.org/wiki/")
    )
    page = wiki_page_base + quote(headword.replace(" ", "_"), safe="_()")
    return {
        "candidate_schema_version": "1.0.0",
        "record_type": "wiktextract_lexical_candidate",
        "headword": headword,
        "normalized_headword": norm(headword),
        "language_code": "en",
        "part_of_speech": pos,
        "wiktionary_pos": pos_raw,
        "source_edition": source_edition,
        "source_page": page,
        "source_dataset": f"{SOURCE_NAME} ({source_edition})",
        "source_dataset_url": source_url,
        "source_license": SOURCE_LICENSE,
        "attribution_notice": ATTRIBUTION,
        "source_revision": row.get("revision") or row.get("revision_id"),
        "etymology_number": row.get("etymology_number"),
        "senses": senses,
        "pronunciations": extract_pronunciations(row),
        "forms": extract_forms(row),
        "relations": extract_relations(row),
        "etymology": row.get("etymology_text") if isinstance(row.get("etymology_text"), str) else None,
        "categories": clean_strings(row.get("categories")),
        "tags": clean_strings(row.get("tags")),
        "editorial_status": "source_imported_unreviewed",
        "persian_translation_status": "missing_requires_translation_and_review",
        "canonical_promotion": "prohibited_until_license_review_and_editorial_validation",
    }

def _source_identity(path: Path) -> dict[str, Any]:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return {
        "path": str(path.resolve()),
        "size_bytes": path.stat().st_size,
        "sha256": digest.hexdigest(),
    }

def _write_checkpoint(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Wiktextract JSONL or JSONL.gz file")
    parser.add_argument("--output", required=True, help="Output candidate JSONL file")
    parser.add_argument("--limit", type=int, default=0, help="Maximum accepted candidates; 0 means no limit")
    parser.add_argument("--word", action="append", default=[], help="Only process this headword (repeatable)")
    parser.add_argument("--edition", default="enwiktionary", choices=sorted(EDITION_CONFIG), help="Source Wiktionary edition label")
    parser.add_argument("--checkpoint", help="Checkpoint JSON path; enables crash-safe resume")
    parser.add_argument("--checkpoint-every", type=int, default=10000, help="Persist checkpoint every N scanned source rows")
    parser.add_argument("--resume", action="store_true", help="Resume from an existing checkpoint and append to its output")
    args = parser.parse_args()
    source, target = Path(args.input), Path(args.output)
    checkpoint = Path(args.checkpoint) if args.checkpoint else None
    if not source.is_file():
        parser.error(f"input file does not exist: {source}")
    if args.limit < 0 or args.checkpoint_every < 1:
        parser.error("--limit must be >= 0 and --checkpoint-every must be >= 1")
    if args.resume and checkpoint is None:
        parser.error("--resume requires --checkpoint")
    if checkpoint is None and args.resume:
        parser.error("--resume requires --checkpoint")
    if checkpoint is None and target.exists():
        parser.error(f"output already exists (refusing overwrite): {target}")
    if checkpoint is not None and checkpoint.exists() and not args.resume:
        parser.error(f"checkpoint already exists (use --resume): {checkpoint}")
    if args.resume and (not checkpoint.is_file() or not target.is_file()):
        parser.error("--resume requires both an existing checkpoint and output file")

    wanted = sorted({norm(x) for x in args.word})
    config = {
        "edition": args.edition,
        "wanted_words": wanted,
        "limit": args.limit,
        "source": _source_identity(source),
    }
    scanned = count = output_bytes = 0
    resume_skip_rows = 0
    completed = False
    if args.resume:
        try:
            state = json.loads(checkpoint.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            parser.error(f"cannot read checkpoint: {exc}")
        if state.get("config") != config:
            parser.error("checkpoint does not match input file, edition, word filter or limit")
        if state.get("completed"):
            parser.error("checkpoint is already complete; refusing duplicate processing")
        resume_skip_rows = int(state.get("scanned_rows", 0))
        count = int(state.get("candidate_records", 0))
        output_bytes = int(state.get("output_bytes", 0))
        if min(scanned, count, output_bytes) < 0:
            parser.error("checkpoint contains invalid negative counters")
        if target.stat().st_size < output_bytes:
            parser.error("output is shorter than the last committed checkpoint")
        # Discard any writes made after the last durable checkpoint.
        with target.open("r+b") as handle:
            handle.truncate(output_bytes)

    target.parent.mkdir(parents=True, exist_ok=True)
    if checkpoint:
        checkpoint.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if args.resume else "x"
    since_checkpoint = 0
    if checkpoint and not args.resume:
        _write_checkpoint(checkpoint, {
            "checkpoint_version": 1, "config": config,
            "scanned_rows": 0, "candidate_records": 0,
            "output_bytes": 0, "completed": False,
        })
    try:
        with target.open(mode, encoding="utf-8") as out:
            for row in iter_rows(source):
                if scanned < resume_skip_rows:
                    scanned += 1
                    continue
                scanned += 1
                if not wanted or norm(str(row.get("word", ""))) in wanted:
                    candidate = make_candidate(row, args.edition)
                    if candidate is not None:
                        out.write(json.dumps(candidate, ensure_ascii=False, separators=(",", ":")) + "\n")
                        count += 1
                since_checkpoint += 1
                if args.limit and count >= args.limit:
                    completed = True
                    break
                if checkpoint and since_checkpoint >= args.checkpoint_every:
                    out.flush()
                    os.fsync(out.fileno())
                    output_bytes = out.tell()
                    _write_checkpoint(checkpoint, {
                        "checkpoint_version": 1, "config": config,
                        "scanned_rows": scanned, "candidate_records": count,
                        "output_bytes": output_bytes, "completed": False,
                    })
                    since_checkpoint = 0
            else:
                completed = True
            out.flush()
            os.fsync(out.fileno())
            output_bytes = out.tell()
        if checkpoint:
            _write_checkpoint(checkpoint, {
                "checkpoint_version": 1, "config": config,
                "scanned_rows": scanned, "candidate_records": count,
                "output_bytes": output_bytes, "completed": completed,
            })
    except Exception:
        if checkpoint is None and target.exists():
            target.unlink()
        raise
    print(json.dumps({
        "source_file": str(source), "scanned_rows": scanned,
        "candidate_records": count, "output_file": str(target),
        "checkpoint_file": str(checkpoint) if checkpoint else None,
        "completed": completed,
        "status": "review_only_not_canonical",
        "license": SOURCE_LICENSE,
    }, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
