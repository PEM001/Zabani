# Implementation roadmap

This is the implementation sequence for the canonical content platform. Items are deliberately staged: a module is not marked complete merely because its folder or placeholder exists.

## Foundation — in progress

- [x] Repository conventions and source-of-truth policy.
- [x] Universal content envelope.
- [x] Vocabulary entry and sense schema.
- [x] Reusable example/sentence schema.
- [x] Expression schema for idioms, collocations, phrasal verbs and fixed phrases.
- [x] Relationship and media asset schemas.\n- [x] Grammar, common-mistake, exercise, library-item, learning-structure and word-form schemas.
- [x] Content coverage, provenance and editorial workflow.
- [x] Initial validator and GitHub Actions workflow.
- [x] Five structural pilot entries: break, car, leg, go, information.\n- [x] Four linked sentence examples with translations, token offsets, sense links and basic sentence analysis.\n- [x] Four linked expression records: break the ice, cost an arm and a leg, take a break, go on.
- [x] Execute CI validation and correct any schema/record issues.
- [x] Add automated checks for schema validity, format fields, unique IDs and local reference integrity.\n- [ ] Add migration fixtures and deeper editorial/source-policy tests.
- [ ] Review pilot records with reliable dictionary/corpus sources before publication.

## Core language content

- [ ] Grammar concepts, rules, patterns and localized explanations.
- [ ] Word forms, inflection rules and spelling variants as independently reusable records.
- [ ] Pronunciation records, dialect variants, audio and speech notes.
- [ ] Collocations and multiword lexical patterns.
- [ ] Phrasal verbs with particle, separability, transitivity and sense-specific behavior.
- [ ] Idioms, common expressions, proverbs and conversational phrases.
- [ ] Semantic relations, synonym/antonym distinctions and semantic networks.
- [ ] Homophones, confusables and common mistakes.
- [ ] Cultural, sensitive, regional, domain-specific and historical usage.
- [ ] Corpus evidence and reproducible frequency/priority datasets.

## Learning content

- [ ] Books, stories, articles and free-form reading.
- [ ] Sentence and token alignment, translations and lexical links.
- [ ] Podcast, film and video transcript/timeline models.
- [ ] Exercise templates, question types, answer feedback and assessment models.
- [ ] Learning programs, paths, versions, lessons and lesson sections.

## Learner systems (separate from public content)

- [ ] Accounts, preferences and profile.
- [ ] Personal dictionary, folders, private notes and tags.
- [ ] Leitner boxes, review schedules and learning events.
- [ ] Progress, attempts, scores, statistics and achievements.
- [ ] Purchases, subscriptions, entitlements and offline licenses.
- [ ] Offline packages, local database generation and synchronization.
- [ ] Future social rooms and learning games.

## Production scale

Bulk vocabulary creation begins only after:
1. the schemas and validator pass CI;
2. pilot records cover distinct grammatical edge cases;
3. editorial/source policy is operational;
4. duplicate and reference checks are reliable;
5. package and release manifests can be generated reproducibly.

Batch size will be selected from measured validation and review throughput. We will increase batch size gradually rather than commit thousands of unreviewed records at once.

## Vocabulary inventory and dossier

- [x] Canonical vocabulary registry with normalized duplicate keys and homograph identity support.
- [x] Generated vocabulary statistics and CI freshness/duplicate checks.
- [x] Expand the vocabulary dossier contract to cover all 20 reference groups and their section-level coverage.

## Vocabulary dossier milestone
- [x] Define the 20-group vocabulary dossier schema and attach it to vocabulary entries.
- [x] Add exact 20-group completeness/uniqueness validation.
- [x] Add the first structured dossier to car, including per-sense example targets and explicit research gaps.
- [ ] Populate the dossier with reviewed, source-backed content and linked independent entities.
