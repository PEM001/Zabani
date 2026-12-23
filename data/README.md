# Canonical data layout

JSON files under this directory are the editable source of truth.

## Partitioning

Partition by content type and target language, then by stable ID or controlled batches as volume grows. Headword filenames are convenient for humans but are not identifiers. If a language grows large, split into deterministic shards (for example alphabetic buckets or ID ranges) and maintain a manifest. Do not rename entity IDs when moving files.

## Vocabulary

`vocabulary/{language-tag}/` contains one independently addressable vocabulary entry per JSON file during the initial authoring phase. The headword is not the primary key; the immutable `id` is.

For large-scale production, a manifest can group files into reproducible batches. A batch should include its schema version, record IDs, file paths, checksum, source/review state and generation metadata.

## Other content types

Use separate directories for `examples`, `expressions`, `grammar`, `common-mistakes`, `books`, `stories`, `articles`, `podcasts`, `films`, `exercises`, `learning-paths` and other entity families as their schemas are introduced.

## Generated output

Never hand-edit generated SQLite databases or release packages. Build them from validated canonical JSON and manifests. Store large media binaries in suitable object storage/CDN or Git LFS only when appropriate; keep metadata and stable references in Git.
