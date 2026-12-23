# Canonical content model

## Universal entity envelope

All independently addressable content entities share:
- `id`: immutable opaque identifier;
- `entity_type`: controlled type name;
- `schema_version`: version of the JSON contract;
- `content_version`: editorial revision;
- `lifecycle_status`: draft/review/approved/published/retired;
- `created_at`, `updated_at`;
- `language_context`: target language and optional locale;
- `provenance`: authorship, sources and review;
- `coverage`: educational, research and publication assessments;
- `primary`, `details`, `supplementary`: type-specific payloads.

## Vocabulary hierarchy

A vocabulary entry represents a lexical headword/lexeme, not a single translation. It contains one or more senses. Each sense has its own:
- part of speech and grammatical behavior;
- definition and localized translations;
- usage labels, domain, region and register;
- frequency evidence and educational priority;
- examples and semantic relations;
- countability/comparability where relevant.

A homograph with a distinct lexical identity may be a separate entry. A polysemous word remains one entry with multiple senses. Never use a translation string as a unique key.

## Sense ordering

Use explicit editorial `display_order` when curated. Keep corpus frequency rank/score and educational priority as separate evidence fields. A derived ordering policy may combine them, but must not invent missing ranks. The order used to produce vocabulary records is a separate production queue.

## Examples

An example is an addressable content entity or reusable block linked to the exact sense it illustrates. It may include:
- sentence text and language/locale;
- one or more translations;
- CEFR level and separate difficulty rating;
- pronunciation variants and audio references;
- tokenization with offsets and lexical/sense references;
- sentence structure and grammar analysis;
- teaching notes and optional exercise links.

Tokenization must support punctuation, contractions, multiword tokens, Unicode and orthographic variants. Never tokenize English solely by splitting on spaces.

## Expressions and word forms

Idioms, common expressions, collocations, phrasal verbs, proverbs and fixed phrases are independent entities linked to their component entries and relevant senses. Inflected forms and spelling variants are explicit searchable forms linked to a canonical entry. Rules may be reusable, but irregular forms and meaningful exceptions must be stored explicitly.

## Semantic relationships

Relationships are typed, directed or symmetric as defined by the relation type, and may link entries, senses, examples, grammar concepts or expressions. Include provenance and optional context. Synonymy is sense-sensitive; avoid implying that two headwords are interchangeable in every context.

## Content library

Books, stories, articles, podcasts, films and transcripts are separate content entities. Their sentences and tokens reference canonical vocabulary/sense IDs. Store offsets, punctuation, timestamps, speaker/chapter/scene metadata and translation variants without copying dictionary definitions.

## Exercises and learning paths

Exercise templates define question type and configuration; individual questions, answer choices, feedback and attempts are separate records. Learning programs, paths, versions, lessons and lesson sections are independently addressable. User attempts/progress are private learner data, never part of public content JSON.
