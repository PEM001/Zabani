# Zabani architecture

## 1. Canonical content and delivery

**Canonical source:** version-controlled JSON records validated against JSON Schema.

**Application delivery:** generated SQLite database(s), media manifests, and downloadable content packages. SQLite is a build output, not a second manually maintained source of truth.

This separation allows editorial review in Git, deterministic builds, offline delivery, and future migration to other clients without coupling content to a UI.

## 2. Content layers

Every content entity uses a shared envelope:
- identity: immutable opaque ID, entity type, schema version, content version;
- lifecycle: draft/review/approved/published/retired state and timestamps;
- language context: target language and optional locale;
- provenance: sources, evidence, author/editor and review information;
- content coverage and quality assessments;
- type-specific payload organized into primary, details, and supplementary sections.

The three content sections express educational importance, not screen layout. Clients choose their own presentation.

## 3. Entity boundaries

Keep independently meaningful entities separate:
- vocabulary entry and its senses;
- translations attached to a specific sense;
- examples and sentence analyses;
- expressions, collocations, phrasal verbs and grammar concepts;
- media assets;
- relationships between entities;
- books, stories, articles, audio/video and their sentence/token annotations;
- exercises, assessments, lessons and learning paths.

Reusable blocks may be referenced by multiple entities. Do not duplicate canonical definitions or media metadata.

## 4. IDs, versions and references

- IDs are opaque UUIDs (or another centrally generated opaque identifier), never derived from a headword.
- Slugs and display strings are not identifiers.
- References use `entity_type` plus `id`; optional version pins are supported.
- A content version changes when the editorial content changes. Schema version changes only when the data contract changes.
- Published records are immutable releases; corrections create a new content version with a changelog.

## 5. Language and localization

Use BCP 47 tags (for example `en`, `en-US`, `en-GB`, `fa-IR`). Target language is distinct from explanation/translation languages. Localization is represented as language-tagged content, with explicit fallback rules; never assume English or Persian is the only interface language.

## 6. Media

Media binaries are not embedded in JSON. A media asset is a separately identified entity with checksum, format, size, duration, language/locale, accent, rights, provenance and storage locations. Entities connect to assets through typed media links. One asset may be reused in many places.

## 7. Offline-first delivery

The app stores downloaded content in local SQLite and media storage. Download packages declare content IDs, versions, dependencies, media, checksums, size and entitlement requirements. User progress and personal data are separate from public content. Offline activity is recorded as append-only events and synchronized idempotently.

## 8. Personal data and entitlements

Public educational content must not contain user-specific notes, folders, review schedules, scores or profile data. Purchases, subscriptions, content entitlements and offline availability are distinct concepts. Server-side authorization remains authoritative; a local download is not itself proof of a permanent license.

## 9. Database strategy

Do not split data into arbitrary numbered databases based only on file size. Build databases by stable content domains or delivery packages (for example core vocabulary, course package, book package) with explicit manifests and cross-database IDs. The build pipeline decides when a package is too large and reports measured size. A catalog/manifest describes all generated databases and their schema/build versions.

## 10. Quality gates

A record is not publishable merely because required fields exist. Validation includes schema, referential integrity, duplicate detection, language tags, source evidence, editorial review, media integrity, coverage and release policy.
