# Schema governance

All contracts use JSON Schema Draft 2020-12. The canonical schemas are versioned in Git and referenced by each record through `schema_version`.

## Rules

1. Do not silently change the meaning of an existing field.
2. Backward-compatible optional additions may increment the minor schema version.
3. Removing/renaming fields, changing types, or tightening constraints in a way that invalidates existing records requires a major version and a migration.
4. Every breaking migration must include a migration note, fixture tests and a rollback strategy.
5. Keep entity-specific schemas small and compose them with shared definitions. Do not create one enormous schema full of unrelated optional fields.
6. Use `unevaluatedProperties` at composed schema roots where needed; avoid an `additionalProperties: false` in a base schema that prevents valid extensions.
7. Pin schema versions in release manifests. Never reinterpret old records against a new schema without an explicit migration.

## Current contracts

- `common/content-envelope.schema.json` — shared entity metadata and coverage.
- `common/relationship.schema.json` — typed cross-entity links.
- `common/media-asset.schema.json` — reusable media metadata and rights.
- `vocabulary/vocabulary-entry.schema.json` — lexical entry and sense model.
- `vocabulary/vocabulary-dossier.schema.json` — the 20-group vocabulary dossier, section statuses, subtopics and links to independent content entities.
- `content/example.schema.json` — example sentence, tokens and syntax analysis.
- `content/expression.schema.json` — idioms, collocations, phrasal verbs and fixed expressions.
- `content/grammar-concept.schema.json` — grammar rules, patterns and references.
- `content/common-mistake.schema.json` — error/correction pairs and explanations.
- `content/exercise.schema.json` — reusable exercise and assessment items.
- `content/library-item.schema.json` — books, stories, articles, podcasts, films and transcripts.
- `content/learning-structure.schema.json` — programs, paths, lessons and sections.
- `content/word-form.schema.json` — inflected forms and reusable inflection rules.

## Validation layers

JSON parsing is only the first check. A release validator must additionally perform JSON Schema validation with format assertions, unique-ID checks, duplicate-headword review, cross-file reference resolution, CEFR/taxonomy checks, language-tag validation, source requirements and media checksum checks.
