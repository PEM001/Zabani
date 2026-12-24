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


## Wiktextract / Wiktionary source adapter

The adapter `tools/import_wiktextract.py` reads an already downloaded Wiktextract JSONL or JSONL.GZ file incrementally and emits attributed lexical-candidate JSONL. It keeps entries whose language is English and whose POS is mapped, and preserves available glosses, tags, examples, IPA/audio metadata, inflection forms, lexical relations and etymology text.

Download information and dataset formats: [Kaikki raw data](https://kaikki.org/dictionary/rawdata.html) and [Wiktextract documentation](https://github.com/tatuylonen/wiktextract). The full English-Wiktionary extract is large; download it to local storage and process it incrementally rather than committing the dump to Git.

Example:

```bash
python tools/import_wiktextract.py \
  --input /data/enwiktionary.jsonl.gz \
  --output build/staging/wiktextract-en.jsonl \
  --limit 1000
```

For a small smoke test, add `--word` with a known headword. The adapter does not download data, call an LLM, translate into Persian, or write canonical Zabani entries. Each output candidate carries Wiktionary source-page attribution and a CC BY-SA 4.0 license notice. Review the applicable license and attribution obligations before redistribution or canonical promotion; share-alike material must not be silently relicensed as proprietary or represented as original Zabani content.

The output is a research/enrichment input, not a publication-ready dictionary entry. Definitions, examples and etymologies remain source-derived and unreviewed. Persian translations are explicitly marked missing. Audio URLs are metadata only and are not downloaded.


## Grouping and Persian translation review queue

Use `tools/prepare_wiktextract_review.py` after the source adapter:

```bash
python tools/import_wiktextract.py --input /data/enwiktionary.jsonl.gz --output build/staging/wiktextract-candidates.jsonl --limit 1000
python tools/prepare_wiktextract_review.py --input build/staging/wiktextract-candidates.jsonl --output build/staging/wiktextract-review-packages.jsonl --summary build/staging/wiktextract-review-summary.json
```

The preparation step groups source rows by edition, normalized headword, part of speech and etymology number. That keeps polysemous senses together while avoiding automatic merging of different parts of speech or separately numbered etymologies. Senses, forms, pronunciations, examples and relation targets are deduplicated deterministically. Each sense receives a separate Persian translation task with a null translation and an explicit review requirement.

The package priority metric is an editorial triage heuristic based on available source evidence (sense, example, form, pronunciation and relation coverage). It is **not** a corpus frequency score, CEFR level or learner-value claim. No ranking is represented as frequency. Source page, revision, dataset, license and attribution metadata are retained for audit.

This command writes only review packages and a summary. It does not generate Persian translations, validate license compatibility, or promote records to the canonical dictionary. Translation tasks remain open until a translator supplies and a reviewer approves a sense-specific Persian rendering. Canonical promotion remains blocked pending source/license review, lexical identity review, Persian translation review and schema validation.


## Live-source smoke test

The CI workflow includes a bounded live-source smoke test using the small Simple English Wiktionary raw extract from Kaikki.org. It imports the first 1,000 accepted English lexical candidates, groups them, and audits provenance, pending Persian translations and promotion blocks. This tests the real source format without downloading the multi-gigabyte full English-edition dump or committing source data.

The smoke-test edition is explicitly recorded as `simplewiktionary`, with its own source URL and Simple English Wiktionary page links. Its glosses are from the Simple English edition and are **not** treated as equivalent to the full English Wiktionary edition. The report is uploaded as a short-lived GitHub Actions artifact. Passing this smoke test validates the ingestion mechanics only; it does not establish lexical completeness, translation quality, corpus frequency or publication readiness.


### Large-dataset grouping and working storage

The review-package builder uses a temporary, disk-backed SQLite database rather than retaining the entire candidate corpus and all grouped packages in memory. It ingests JSONL in batches, groups one lexical identity at a time, writes completed packages to the work database, and streams the final packages in deterministic priority order. By default the database is temporary and removed after a successful run. Use `--work-db /path/to/work.sqlite3` when an operator needs to retain the intermediate database for inspection; the path must not already exist. Keep sufficient free disk space for the candidate JSONL, SQLite working database and grouped output. This improves memory scalability but is not a checkpoint/resume mechanism, and it does not make the full-dataset import or license review complete automatically.


### Checkpoint and resume for large source dumps

For long imports, persist a checkpoint beside the candidate JSONL:

```bash
python tools/import_wiktextract.py \
  --input /data/enwiktionary.jsonl.gz \
  --output build/staging/wiktextract-candidates.jsonl \
  --edition enwiktionary \
  --checkpoint build/staging/wiktextract-import.checkpoint.json \
  --checkpoint-every 10000
```

If the process is interrupted, rerun the same command with `--resume`. The importer validates the source file identity (resolved path, byte size and SHA-256 digest), edition, word filter and candidate limit against the checkpoint. It truncates any output written after the last durable checkpoint, then replays the already-scanned input rows and continues appending, preventing duplicate committed candidates. For gzip inputs, replay requires decompressing and scanning from the beginning up to the saved row; this is crash recovery, not constant-time random access. The digest check adds one sequential read of the compressed source before import/resume, ensuring that a changed rolling download cannot silently be combined with old output. Use an immutable source snapshot and preserve both the source file and checkpoint during a run. A completed checkpoint cannot be resumed; start a new output/checkpoint pair for a fresh import. Checkpointing does not authorize canonical promotion or bypass source-license review.


### Full English-edition bulk run

The repository workflow has an explicitly manual `workflow_dispatch` option named `run_full_english_import`. It downloads the current full English-edition raw Wiktextract JSONL.gz extract from Kaikki.org, verifies gzip integrity, records the archive SHA-256, imports every accepted English lexical candidate (no arbitrary 1,000-row cap), and creates disk-backed lexical review packages. The raw dump contains entries for many languages; the adapter retains only English-language lexical records with supported parts of speech and at least one gloss. The bulk job has a six-hour execution limit and uploads review packages and a source/checkpoint report as an artifact. It does not write canonical Zabani vocabulary records, produce Persian translations, or establish that 200,000 distinct usable lexical identities have been obtained. The actual grouped identity count in the run summary is the authoritative result.

The raw source is a rolling Kaikki.org download, not a version-pinned URL. The importer hashes the downloaded file with SHA-256 and stores that digest in its checkpoint identity, so a resume refuses a different source snapshot even if its file size happens to match. For reproducible research, retain the downloaded archive or its checksum and note the extraction date reported by the source page. Source licensing and attribution still require separate review before any downstream redistribution or canonical promotion.


To start the full import, open the repository's **Actions → Validate content → Run workflow**, enable `run_full_english_import`, and leave `resume_from_run_id` empty. If a run fails after the checkpoint artifact is saved, start another workflow run with the same full-import option and set `resume_from_run_id` to the failed run's numeric Actions run ID. The workflow downloads the saved candidate JSONL and checkpoint, downloads the current source again, verifies the exact SHA-256 snapshot, then resumes from the last durable checkpoint or reuses a completed candidate import. The failed run's checkpoint artifact is retained for seven days. Do not use a different source snapshot when resuming.


### Completed full English-edition source import (2026-12-24)

A full run against the Kaikki.org English Wiktionary raw Wiktextract snapshot completed successfully in GitHub Actions run [51537929639](https://github.com/PEM001/Zabani/actions/runs/51537929639). The downloaded compressed source snapshot SHA-256 was `5ff2c072f8099f2d2ce484bd6957bf179f046d2ad37bc36555edf8bb84cb5291`.

The importer scanned 11,121,531 source rows and emitted 1,279,705 accepted English lexical candidate rows. Disk-backed grouping produced 1,262,291 lexical review packages, containing 1,495,025 distinct source senses and 706,464 source examples. This is a source snapshot count, not a claim that the project now has 1.26 million verified dictionary entries or publication-ready learner records.

The resulting review-only package, candidate JSONL, checkpoint and source checksum are preserved in the [`wiktextract-en-review-batch` Actions artifact](https://github.com/PEM001/Zabani/actions/runs/51537929639/artifacts/17748487812), retained until 2027-01-23. The run created zero canonical vocabulary records, zero Persian translations and zero corpus-frequency ranks. All 1,495,025 sense-specific Persian translation tasks remain open; source/license and editorial review are still required.

The 200,000-row bounded run was also completed successfully in [run 51537144457](https://github.com/PEM001/Zabani/actions/runs/51537144457), yielding 197,269 grouped lexical identities. It served as a capacity and throughput check before the full snapshot run.

After the successful full import, the workflow's bulk job was returned to manual-only execution so ordinary pushes do not repeatedly download and process the full source dump. The first-200k validation job is pinned to its original commit and will not rerun on later pushes.


### Persian translation queue export

The full-source grouped review artifact can be converted into a sense-level Persian translation queue with `tools/export_persian_translation_queue.py`. The exporter produces JSONL for downstream processing, TSV for human translation/review, and a manifest. Tasks retain their source glosses, tags, categories, same-sense examples, source pages, source edition and license-review requirement. Every translation field remains null and every task is marked `needs_translation`; no machine translation or canonical promotion occurs.

Tasks are divided into numbered batches of 1,000. Ordering uses the existing editorial evidence-coverage heuristic plus per-sense context availability; this is explicitly not a corpus-frequency estimate or CEFR ranking. The dedicated workflow downloads the immutable full-source review artifact from run 51537929639 and publishes `zabani-persian-translation-queue`.

Completed export (2026-12-24): 1,262,291 grouped packages produced 1,495,025 sense-specific translation tasks across 1,496 batches. The manifest reports zero filled translations and zero canonical records. Artifact: [queue export run 51541619297](https://github.com/PEM001/Zabani/actions/runs/51541619297), [download queue artifact](https://github.com/PEM001/Zabani/actions/runs/51541619297/artifacts/17750365094), retained until 2027-01-23. The queue is a work allocation and review artifact, not a publishable bilingual dictionary.


### Persian translation submission validation

After translators fill a batch, preserve the original `task_id` and submit one JSON object per line. Required fields are `task_id`, `translation`, `translation_status`, and `translator`; use `review_status` and `reviewer` for editorial review. The validator checks task identity, duplicate/unknown submissions, non-empty Persian-script output, obvious placeholders, accidental verbatim source-gloss copies, and approval metadata.

```bash
python tools/validate_persian_translations.py \\
  --queue build/translation-queue/persian-translation-tasks.jsonl \\
  --submissions build/translation-queue/batch-0001-submissions.jsonl \\
  --output build/translation-queue/batch-0001-validated.jsonl \\
  --report build/translation-queue/batch-0001-validation.json
```

The validator is a structural and basic-script check, **not** a semantic translation evaluator. Valid submissions remain review data; even an approved translation cannot enter canonical vocabulary through this tool. Promotion requires a separate editorial and schema-validation process. Invalid rows are reported with task IDs and reasons; the command exits non-zero if any row is invalid.


### Batch machine-translation worker (drafts only)

`tools/translate_persian_batch.py` is an opt-in worker for an OpenAI-compatible Chat Completions endpoint. It reads the sense-level JSONL queue, sends each sense with its POS, glosses, tags and up to five same-sense examples, and writes one draft submission per successful task. It does **not** overwrite the source queue or write canonical vocabulary.

Set credentials outside the repository and run a small pilot first:

```bash
export OPENAI_API_KEY="..."
export ZABANI_LLM_MODEL="gpt-4.1-mini"
python tools/translate_persian_batch.py \
  --queue build/translation-queue/persian-translation-tasks.jsonl \
  --output build/translation-queue/machine-drafts.jsonl \
  --max-tasks 25 --requests-per-minute 10
```

The worker requires HTTPS (except localhost), supports compatible custom endpoints through `ZABANI_LLM_BASE_URL`, retries transient failures with backoff, limits request rate, flushes durable output checkpoints, and resumes by skipping task IDs already present in the output file. Keep the output file between runs to resume. Never commit API keys, raw provider responses, or private credentials.

Successful results are marked `pending_review`, identify the model in `translator`, and include a prompt version and source-task digest. The worker performs only a basic Persian-script check; it cannot establish translation correctness. Failed tasks are reported to stdout and remain eligible for a later retry. Use `tools/validate_persian_translations.py` after generation to check structural consistency. Human review remains mandatory, and canonical promotion remains blocked. Start with a small sample, manually inspect terminology and sense alignment, then scale only after the pilot is accepted. Provider usage may incur charges.


### GitHub Actions translation pilot

The manual workflow `.github/workflows/persian-translation-pilot.yml` runs a bounded translation pilot against the archived queue artifact. Before dispatching it, add an Actions repository secret named `OPENAI_API_KEY` in the repository settings. Optionally define the Actions variable `ZABANI_LLM_MODEL`; the default is `gpt-4.1-mini`. The workflow accepts a task cap (default 25) and requests-per-minute limit (default 10), validates the generated rows, and uploads a 30-day review-only artifact. It does not commit generated translations or promote canonical records. Do not start a large run before manually checking the pilot output and provider costs.


### Disk-backed translation at million-task scale

The Persian translation worker builds a temporary SQLite index on local disk rather than loading the full queue and all completed task IDs into Python memory. Queue task payloads and completed IDs are indexed on disk; tasks are then read in deterministic queue order and written incrementally. On restart, the worker first truncates any incomplete trailing JSONL record left by an interrupted append, then scans the existing output and reconstructs the completed-ID index, rejecting unknown or duplicate IDs before making further provider calls. The temporary index is discarded after the run; the JSONL output remains the durable resume record. This reduces RAM pressure, but requires free disk space for a SQLite copy of the queue and index. Provider calls remain opt-in, rate-limited and potentially billable; outputs remain machine drafts requiring human review.


### Disk-backed translation submission validation

The submission validator also builds a temporary SQLite index of queue task IDs and source payloads, then streams submissions directly into the validated JSONL output. It does not retain the 1.5-million-task queue or all accepted translations in RAM. Duplicate and unknown submissions are detected through indexed lookups. The report retains up to 1,000 detailed issue examples and includes the total invalid-row count plus an `issues_truncated` flag, preventing malformed large batches from exhausting memory. Structural validation still cannot judge semantic translation accuracy; every accepted row remains review data and canonical promotion stays blocked.


### Resumable GitHub Actions translation batches

The manual translation workflow accepts `max_tasks` (1–10,000), a provider rate limit and an optional `resume_from_run_id`. Each run writes a cumulative `machine-drafts.jsonl`, validates the full accumulated output and uploads it as `zabani-persian-translation-pilot-RUN_ID`. To continue, start the workflow again and set `resume_from_run_id` to the previous run's numeric ID; the workflow restores that artifact, appends only tasks not already present, and publishes a new cumulative artifact. Keep the chain of run artifacts until the work is complete because artifacts expire after 30 days. A failed or partial run can also be used as the resume source if its upload step produced an artifact. Each run is capped at 10,000 new requests to limit accidental spend; begin with a small pilot and inspect translations before increasing the cap. The workflow never promotes these drafts into canonical vocabulary.
