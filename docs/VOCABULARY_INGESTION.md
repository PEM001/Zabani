# Scalable vocabulary ingestion

## Purpose

`tools/ingest_vocabulary.py` imports large, source-backed word lists into a reviewable staging batch. It is the first step of the vocabulary production line, not a dictionary scraper and not a content-completion shortcut.

## Input contract

Use UTF-8 TSV with these required columns:

- `headword`
- `part_of_speech` (controlled value from the vocabulary schema)
- `definition` (source-supported English definition for the supplied sense)
- `fa_translation` (human-checked Persian gloss)
- `source_id`
- `source_type`
- `source_title`
- `source_url` (absolute HTTPS URL)

Optional columns: `source_publisher`, `lexical_identity_key`.

A separate row represents a distinct sense only after the importer is extended to support curated multi-sense grouping. Do not duplicate a headword as separate entries merely to represent polysemy. Use a distinct `lexical_identity_key` only for independently justified homographs.

## Run

```bash
python tools/ingest_vocabulary.py \
  --input data/import-templates/vocabulary-import-template.tsv \
  --output-dir build/staging/vocabulary/en \
  --language en
```

The output directory must be empty. Each record gets a deterministic UUIDv5 identity, a schema-shaped draft envelope, one source-attributed seed sense, a 20-group dossier explicitly marked `not_researched`, and a batch manifest. Existing canonical identities are rejected by default.

## Safety and quality boundaries

- The tool does not invent IPA, word forms, examples, frequency ranks, CEFR labels, etymology, regional usage or corpus claims.
- The source URL and source metadata are retained, but their accuracy and the definition/translation still require review.
- Imported records are staging-only. The tool does not alter `data/vocabulary/en`, the canonical registry, statistics or pilot manifest.
- A successful import means only that rows passed input checks and were staged. It does not mean they passed JSON Schema, lexical review or publication checks.
- Do not point the output directory inside `data/`; staging imports are not canonical records.

## Production pipeline roadmap

1. **Ingestion (implemented):** strict TSV contract, stable identity, duplicate checks, staging manifest.
2. **Source adapters:** licensed/open dictionary and corpus adapters with source-specific attribution and license checks.
3. **Enrichment:** sense discovery, pronunciation, inflections, grammar patterns, examples, translations and lexical relations.
4. **Validation:** JSON Schema, reference integrity, duplicate detection, language checks, translation review and coverage audits.
5. **Editorial queue:** prioritize high-value headwords and route uncertain claims for human review.
6. **Promotion:** a separate explicit promotion command will update canonical files and regenerate all indexes/manifests only after validation.

Bulk ingestion must never silently turn a seed record into a completed learner dossier.
