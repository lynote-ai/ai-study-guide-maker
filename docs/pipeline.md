# How a study guide is generated

The open edition uses one configurable chat model. A second pass can catch errors made while writing. It can also repeat them. Open the source in context before relying on an answer.

## Guide language

The web app sends `guide_language: "en"` unless the learner selects **Match materials**. The courses API also accepts `"source"`, the default for omitted values and existing records. Each guide keeps this preference through retries and chapter questions. This setting affects new guides. Original citations, filenames and locations are preserved. Source-only fallback chapters therefore remain in the original language.

The English prompt applies to drafting, arranging, review and Ask. The server also screens for Chinese text in generated prose and questions. This is a limited check. Review translated terminology, units and conditional rules in context.

## 1. Read

The local parsers retain locators such as a page, slide, sheet range or section. They split long passages before sampling. A short slide can carry the only departure time in a whole deck. Empty pages reported by a parser and file-level sampling leave warnings. Scans require a text layer.

Each source stores up to 200,000 characters of extracted passages. A guide can select up to eight batches of 6,500 source characters. The sampler rotates across materials, taking the ends and intermediate passages in turn, then restores source order. Budget limits apply before the model sees the goal. A selected passage can still contain facts the model misses. Long files may need a smaller, focused upload.

## 2. Select and arrange evidence

[planning.py](../server/app/planning.py) sends the learning goal and identified passages for each batch. The model is asked for up to ten points. The server checks each quote at the supplied location after folding whitespace. A quote shorter than 24 characters also needs sentence boundaries and enough linguistic content. Very short labels and bare numbers can be rejected. Duplicate quotes within a file count once. Matching words do not establish that a claim is true.

At least two accepted points are needed. The selection step prioritizes core points and keeps at most 40, reserving space for each represented file. The outline receives the goal and actual quotes. It should group a rule with its exception, a correction with the earlier rule, or related calculations together. Unknown and repeated IDs are ignored, omitted points are grouped automatically and the result is capped at eight chapters.

## 3. Draft and check

[writing.py](../server/app/writing.py) requests a takeaway, the original passages, a short summary, a concept check and at least one application. The [practice target](../server/app/practice.py) starts at two questions per chapter and increases to three at four evidence points and four at six points. A chapter can finish below that target. Guided mode allows more room for a derivation. For simple materials both modes can be short.

[validation.py](../server/app/validation.py) checks literal quotations, common numerical and clock-time changes, option and answer IDs, duplicates, some hint leaks and question references. One rewrite is allowed for an invalid draft or incomplete set of questions. The server builds citations from stored passages. It does not accept an invented source location from a question.

## 4. Review before saving

The configured model receives a separate review request for each group of drafts. It checks the lesson, summary, quiz key, explanations, cited premises, boundary cases and support for the goal. A whole-guide summary is withheld if the full guide could not be reviewed together. The [practice reviewer](../server/app/writing.py) may request replacement questions and check them again. [Teaching checks](../server/app/teaching.py), chapter count, rewrites and retries can all affect call count, cost and waiting time. See [guide quality](guide-quality.md) for measured limitations.

- A question can draw additional evidence from the same or an earlier chapter in the review group. Only existing passage indices resolve. A general-rule question can receive a fixed instruction to choose the answer true in all permitted cases. Options without detected positional references are shuffled deterministically while preserving answer IDs.
- Missing approvals and bad evidence references withhold affected questions. An unverified lesson becomes a reading-only chapter of excerpts. A missing source, an unmet goal, a sampled input or limited practice produces a visible warning.
- A usable result has `status=ready`. Check `stage=partial` for limitations and `quality` for warnings, degraded chapters and counts of stored segments, selected segments and retained points by source. Counts describe processing, not comprehension. Fewer than two usable points or invalid endpoint credentials fail the job.
- One SQLite transaction publishes all chapters. Run a single API worker per database. Startup flags interrupted jobs as failed so they can be retried. Existing guides remain intact. Re-upload an original if an earlier parser discarded part of the file.

## 5. Study

The first chapter opens immediately. Complete its quiz, or open a reading-only chapter, to continue. Answers, explanations and per-question citations are revealed after a response. The web app sends a zero-based `question_index` for quiz submissions and `previous_text` for note edits. Stale edits can return HTTP 409. Older clients omitting these fields have weaker protection against concurrent changes. Ask uses the current lesson and source quotes.

The built-in [memory example](../examples/memory/) loads prewritten chapters and quizzes without model calls. It tests the study experience. Use fresh materials to evaluate generation.
