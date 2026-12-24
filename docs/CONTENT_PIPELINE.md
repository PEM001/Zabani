# Content authoring and release workflow

## Lifecycle

1. **Draft** — authored content; may be incomplete.
2. **In review** — schema-valid content awaiting editorial and factual review.
3. **Approved** — content passed the required checks for its content type.
4. **Published** — included in a named release/package.
5. **Retired** — no longer offered for new learning; references remain resolvable.

A lifecycle state is not a coverage score. Keep the two concepts independent.

## Coverage dimensions

Track separately:
- **Educational coverage:** whether the information needed by a learner is present.
- **Research coverage:** whether relevant claims have been investigated and supported.
- **Publication readiness:** whether the record meets release criteria.

Coverage statuses: `complete`, `in_progress`, `pending_review`, `not_started`, `not_applicable`, `not_researched`, `unavailable`, `rejected`.

Do not treat a missing fact as zero, false, or an empty claim. Use an explicit status and explain the reason where useful. Never fabricate frequency ranks, IPA, etymologies, regional labels, citations, or examples to satisfy a target count.

## Sources and evidence

Every factual or frequency-sensitive claim should be traceable to one or more sources. Store bibliographic/URL metadata, publisher/author where known, access date, source type, relevant locator (page/section/corpus query), and the claims supported. Distinguish primary sources, dictionaries, corpora, reference grammars and secondary commentary. Record conflicting evidence rather than silently choosing one.

## Example policy

Example counts are targets, not quotas that justify invented sentences. For the most common primary sense, the editorial target is 30 strong examples, distributed as five per CEFR band A1-C2 when suitable examples exist. Other senses use adaptive targets based on frequency, educational value and difficulty. Record target and actual counts with a coverage status. CEFR describes language proficiency demand; exercise difficulty is a separate measure.

## Production priority

Maintain a queue separate from the display order of senses. Initial priority tiers:
- P0 essential, very high-frequency language;
- P1 everyday high-use language;
- P2 general medium-use language;
- P3 advanced or specialist language;
- P4 rare, regional or highly specialized language.

Prioritize frequency, everyday usefulness, learner value, broad contexts, CEFR relevance and phrase-building value. Frequency claims must cite a corpus/source and methodology. Queue priority never bypasses quality gates.

## Batch production

Generate and review manageable batches. Each batch must:
- have a manifest and stable IDs;
- keep the manifest an exact inventory: every listed path, ID, entity type and per-type count must match canonical files, with no omitted or duplicate records;
- validate against the pinned schema version;
- pass duplicate and reference checks;
- report errors, warnings and coverage;
- be committed with a descriptive message;
- be reproducible and traceable to its sources.

Batch size is selected by validation/review capacity, not an arbitrary promise of 1,000 records. Start with small pilot batches, then scale when error rates and review throughput are known.

## Release checks

A release must have:
- schema-valid records;
- resolved required references;
- unique IDs and normalized headword/sense handling;
- valid BCP 47 language tags and CEFR values;
- source and rights checks where applicable;
- no unresolved blocking editorial issues;
- valid media checksums and file references;
- a generated release manifest and changelog.


## Scalable vocabulary ingestion

Use `tools/ingest_vocabulary.py` to stage source-backed lexical rows in batches. The importer enforces a strict TSV contract, stable lexical identity, duplicate checks and source attribution. It creates draft seed records with all dossier gaps explicitly marked `not_researched`.

Staging success is not content approval. Imports must be enriched, schema-validated, referentially checked and editorially reviewed before a separate promotion step can add them to canonical datasets. The importer intentionally does not generate unsupported pronunciation, examples, frequency, etymology or regional claims.
