# Zabani

A structured, multilingual language-learning content platform.

## Project principles

- Content is authored and maintained as validated JSON.
- SQLite databases are generated build artifacts for application delivery; they are not the canonical authoring source.
- Content records use stable opaque IDs and explicit schema/content versions.
- Vocabulary entries, senses, examples, expressions, grammar concepts, media assets, and learning activities are separate linked entities.
- Localization is language-tagged (BCP 47), not hard-coded into language-specific columns.
- Missing research is represented explicitly; unknown facts are never invented to fill fields.
- Editorial quality, research coverage, educational coverage, and publication readiness are tracked separately.
- Public learning content is kept separate from private learner data.

## Repository map

- `schemas/` — machine-readable JSON Schema contracts.
- `data/` — canonical authored content, partitioned by content type and language.
- `media-manifests/` — metadata and references for media assets (binary media is stored separately).
- `taxonomy/` — controlled vocabularies such as parts of speech, CEFR levels, and relation types.
- `docs/` — architecture, editorial policy, workflows, and contributor guidance.
- `tools/` — validation, vocabulary ingestion, indexing and audit tooling.
- `dist/` — generated delivery artifacts; do not hand-edit.

## Current status

This repository is in its foundation phase. The initial schemas and sample records are being established and tested before bulk content production begins.

## Vocabulary production

The source-backed staging importer is documented in [`docs/VOCABULARY_INGESTION.md`](docs/VOCABULARY_INGESTION.md). It creates reviewable draft batches without modifying canonical datasets or fabricating missing lexical facts.

## Content contribution

Do not add unvalidated content directly to release datasets. Follow the schema and editorial workflow documented in `docs/CONTENT_PIPELINE.md`.
