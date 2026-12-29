# Architecture

The open edition is one process you can run with your own model key. Deployment steps are in [deploy.md](deploy.md) ([中文](deploy.zh-CN.md)). It organizes each study guide as a chapter-by-chapter learning path and leaves accounts, billing, and the hosted workspace on [Lynote](https://lynote.ai/ai-study-guide-maker?utm_source=github&utm_medium=docs&utm_campaign=study_guide_maker_oss).

```mermaid
flowchart LR
  shelf[Course shelf]
  parse[Local parsers]
  extract[Grounded concepts]
  arrange[Chapter order]
  write[Lesson and quiz]
  study[Study workspace]
  model[Your chat model]

  shelf --> parse --> extract
  extract --> arrange --> write --> review[Review evidence] --> study
  review --> model
  extract --> model
  arrange --> model
  write --> model
  study --> model
```

## Pieces

| Piece | Role |
| --- | --- |
| `web/` | Shelf, generation progress, and the study workspace. Vite in development, static files behind the API in Docker. |
| `server/app/parse.py` | PDF, Word, PowerPoint, Excel, text, HTML, CSV, subtitles, public web pages, and YouTube captions when a transcript is public. Audio and video go to your transcription endpoint. |
| `server/app/pipeline.py` | Coordinates extraction and planning in `planning.py`, drafting and review in `writing.py` and evidence checks in `validation.py`. |
| `server/app/sample.py` | The three-note memory path. It does not call a model. |
| `data/learning-path.db` | SQLite on the machine that runs the server. Uploaded binaries are not kept; extracted text is. |

## Request flow

1. The shelf stores extracted spans for each card.
2. Generate copies those spans onto a course and starts the pipeline.
3. The study page polls `GET /api/courses/{id}` until `status` is `ready` or `failed`.
4. A ready guide may have `stage=partial`. The workspace shows limitations and source coverage. Unlock the next chapter by completing the current quiz or opening a reading-only chapter.
5. Ask sends only the current lesson and its source quotes to the model.

## What stays on Lynote

The hosted product at [lynote.ai/ai-study-guide-maker](https://lynote.ai/ai-study-guide-maker?utm_source=github&utm_medium=docs&utm_campaign=study_guide_maker_oss) is the full study workspace: accounts, image reading, long-document processing, lecture transcription, and the shared notes for a guide. The open edition builds interactive study guides with a model endpoint you configure.
