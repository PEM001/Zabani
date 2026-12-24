# Vocabulary Batch Completion Standard

## Binding production rule

A vocabulary batch is exactly 100 new headwords. A batch is not complete when 100 JSON files exist; it is complete only when every entry passes the content, relationship, teaching, research, and editorial gates below. Existing entries do not count toward the next 100-word batch. Do not increase the batch size by adding shallow records.

## Definition of done for every headword

### 1. Lexical identity
- Canonical headword, normalized form, part(s) of speech, spelling and variant policy.
- Distinguish independent homographs and genuinely different parts of speech.
- Searchable inflections and spelling variants are linked to the canonical entry.

### 2. Senses and Persian localization
- Include the useful contemporary senses, ordered by learner value; do not invent obscure senses.
- Each sense has a learner-friendly English definition, accurate Persian equivalent(s), usage labels, grammar behavior and sense-specific examples.
- Explain translation distinctions where one Persian equivalent would hide an English distinction.
- Mark countability, transitivity and comparability per sense when relevant.

### 3. Pronunciation
- IPA for relevant standard varieties (at minimum en-US and en-GB when they differ materially), stress/syllable notes when useful.
- Audio references only when the asset exists and its license/provenance is recorded.
- Never guess IPA or claim an audio asset exists.

### 4. Inflection and derivation
- Correct plural, third-person singular, past, past participle, -ing, comparative/superlative and possessive forms as applicable.
- Irregularity is explicit. Derivational family and compounds are linked where useful.
- Mark genuinely inapplicable forms as not_applicable rather than omitting the question silently.

### 5. Grammar and patterns
- Part-of-speech-specific syntax, complements, prepositions, countability, transitivity, verb patterns, adjective complementation and adverb position as relevant.
- Include contrasts that prevent predictable Persian-speaker errors.
- Every pattern has at least one natural example.

### 6. Examples and sentence teaching
- Examples are natural, varied, non-duplicative, sense-linked, level-labelled and accurately translated into Persian.
- Include affirmative, negative, question, tense/aspect, person and context variation where they naturally apply.
- Target counts are adaptive to frequency and sense importance; never pad with repetitive templates.
- Each example has enough context to teach the intended sense. Sentence analysis/teaching notes are added where they add learning value.

### 7. Lexical relationships
- Relevant collocations, fixed expressions, idioms and phrasal verbs are separate reusable entities, linked back to the correct sense.
- Include synonyms, antonyms, near-synonyms, confusables and homophones with distinctions, not just lists.
- Word formation and semantic network links are recorded where useful.
- For a section with no meaningful relation, explicitly mark not_applicable and explain briefly.

### 8. Usage and context
- Register, formality, spoken/written preference, regional differences (especially US/UK where relevant), domain usage, cultural/sensitive usage and historical notes.
- Avoid claims about regional or historical usage without reliable sources.
- Mark researched absence separately from not_researched.

### 9. Common mistakes and learning support
- Include likely learner errors, corrected forms, explanations and contrastive examples.
- Add memory aids, retrieval cues, mini-practice or exercise links when pedagogically useful.
- Avoid asserting an error is common without evidence or clear editorial rationale.

### 10. Research, provenance and publication
- Dictionary/corpus/grammar references for factual claims, with source IDs, edition/version, access date and relevant scope.
- Frequency claims require a named corpus, version, region/register and method; otherwise frequency is not_researched.
- Etymology and historical claims require sources; otherwise explicitly not_researched.
- Editorial review, linguistic review, Persian localization review and validation are separate gates.
- No entry is publication-ready merely because it passes JSON Schema.

## The 20 dossier groups

Every entry must contain each group exactly once. Every group must have populated subtopics with a clear status and explanation. Allowed terminal states are complete, not_applicable, unavailable, or not_researched. in_progress and pending_review mean the entry is not complete.

1. identity_spelling
2. meanings_senses
3. translations
4. pronunciation
5. word_forms_inflections
6. grammar_word_patterns
7. examples_sentence_structure
8. expressions_idioms
9. phrasal_verbs
10. collocations
11. word_formation_compounds
12. semantic_relations
13. homophones_confusables
14. usage_register
15. regional_usage
16. domain_specific_usage
17. etymology_history
18. culture_sensitive_usage
19. common_mistakes
20. learning_support

A group can be complete with a well-justified not_applicable result for individual subtopics. "No data added" is not a valid not_applicable explanation. not_researched is honest but does not pass the completion gate.

## Batch-level acceptance

A batch is accepted only when:
- Exactly 100 unique new vocabulary identities are present in the batch manifest.
- All 100 entries pass JSON Schema and referential-integrity validation.
- All 20 groups in all 100 entries pass the dossier gate.
- All senses have accurate Persian localization and linked examples appropriate to their meaning.
- All generated examples and translations pass editorial review; templated filler is rejected.
- All referenced related entities exist and point to the correct sense.
- Research claims are sourced; unsupported frequency, IPA, etymology and regional claims are rejected.
- The batch audit reports zero blocking errors and zero unresolved placeholders.
- CI passes on the exact commit containing the batch.

## Operational rule for Zabani

Do not announce a batch as complete while any of its entries are merely seeds, while any dossier group is in progress, or while the audit/CI is pending. Report counts of completed, reviewed, and blocked entries separately. If the available evidence does not support a claim, record the gap honestly rather than fabricate it.
