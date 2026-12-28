# Changelog

## Unreleased

- Present the existing Learning Path app as Lynote AI Study Guide Maker in both READMEs, deployment guides and the app. The built-in Memory guide uses the same three notes and chapter checks.
- Add English and Chinese 27-second walkthroughs, a sample question with a hint and source, and a new social preview.
- Point clone and marketplace instructions at the new repository name. The plugin and skill still use `ai-tutor`.
- Clarify the tutor benchmark count and remove the claim that four malformed or empty exchanges were premature actions. The earlier narrated tutor demonstrations remain in `docs/media/`.

## 0.2.0 — 2026-12-13

A study agent skill and a benchmark of how models behave when a student asks them to act.

- `skills/ai-tutor`: a registry of 21 functions at four levels (do, confirm, link, never), twelve rules, and `tutor.py`, which answers every call by its level and computes Mastered and today's plan from the log.
- `bench`: 48 scripted cases judged by code, two conditions, three runs, mock models, batch and budget options.
- First results: 19 models, in `bench/results/2026-12-13`.
- Claude Code plugin manifest.
- README in English and Chinese rebuilt around the findings, with a 32-second demo and a table of what each of the three paths needs.
- CI starts the app from a clean checkout with no key and opens the sample course.

## 0.1.0 — 2026-11-15

First public open edition of the chapter learning path.

- Shelf for documents, subtitles, public pages, and YouTube links that expose captions.
- Grounded pipeline: a concept or question is kept only when its quote is in the source.
- Study cycle with the next chapter locked until the current quiz is finished.
- Three-note memory sample that runs with no model key.
- Docker Compose, configuration docs, and CI for the API tests and the UI build.
