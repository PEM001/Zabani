#!/usr/bin/env python3
"""Stream Wiktextract JSONL into attributed, review-only lexical candidates.

This adapter preserves source attribution and source-license metadata. It does
not promote imported material into Zabani's canonical vocabulary collection.
"""
from __future__ import annotations

import argparse
import gzip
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

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Wiktextract JSONL or JSONL.gz file")
    parser.add_argument("--output", required=True, help="Output candidate JSONL file")
    parser.add_argument("--limit", type=int, default=0, help="Maximum accepted candidates; 0 means no limit")
    parser.add_argument("--word", action="append", default=[], help="Only process this headword (repeatable)")
    parser.add_argument("--edition", default="enwiktionary", help="Source Wiktionary edition label")
    args = parser.parse_args()
    source, target = Path(args.input), Path(args.output)
    if not source.is_file():
        parser.error(f"input file does not exist: {source}")
    if target.exists():
        parser.error(f"output already exists (refusing overwrite): {target}")
    wanted = {norm(x) for x in args.word}
    count = scanned = 0
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with target.open("x", encoding="utf-8") as out:
            for row in iter_rows(source):
                scanned += 1
                if wanted and norm(str(row.get("word", ""))) not in wanted:
                    continue
                candidate = make_candidate(row, args.edition)
                if candidate is None:
                    continue
                out.write(json.dumps(candidate, ensure_ascii=False, separators=(",", ":")) + "\n")
                count += 1
                if args.limit and count >= args.limit:
                    break
    except Exception:
        if target.exists():
            target.unlink()
        raise
    print(json.dumps({
        "source_file": str(source), "scanned_rows": scanned,
        "candidate_records": count, "output_file": str(target),
        "status": "review_only_not_canonical",
        "license": SOURCE_LICENSE,
    }, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
