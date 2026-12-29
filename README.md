# Lynote AI Study Guide Maker

**Turn lecture notes, PDFs and slides into an interactive study guide.** Review one chapter at a time, check key ideas against the original text and try a question before you see the answer.

[**Create a guide on Lynote ↗**](https://lynote.ai/ai-study-guide-maker?utm_source=github&utm_medium=readme&utm_campaign=study_guide_maker_oss&utm_content=hero_en) · [Try a question](#try-a-question) · [Run locally](#run-locally) · [Guide quality](#study-guide-quality) · [Tutor skill](#ai-tutor-skill) · [Tutor benchmark](#tutor-benchmark) · [中文](README.zh-CN.md)

[![Three notes become a guide on memory. Read a passage, review the chapter, ask for a hint and check the source after answering.](docs/media/study-guide.gif)](docs/media/study-guide.mp4)

[Watch the 27-second demo](docs/media/study-guide.mp4) · [Open the three source notes](examples/memory) · [MIT license](LICENSE) · [Product Hunt](https://www.producthunt.com/products/lynote-ai-study-agent?launch=lynote-ai-study-agent)

## Inside the sample guide

You can recite a definition while the book is open. How much will you remember a few seconds after looking away? The built-in psychology example follows a memory from its first moment to the day of the exam.

![The Memory example has three source notes, three chapters, nine quotes, three summaries and six questions.](docs/images/guide/overview.png)

| Original note | What you should be able to explain |
| --- | --- |
| [01 · Encoding](examples/memory/01-encoding.md) | Why does connecting an idea to an example help you remember it? |
| [02 · Storage](examples/memory/02-storage.md) | How does rehearsal differ from consolidation? |
| [03 · Retrieval](examples/memory/03-retrieval.md) | What can feedback tell you after a failed attempt? |

## Try a question

From chapter 2, **Storage**. Pick an option before opening the explanation.

**What happens to a short-term trace that is not rehearsed?**

- A. It fades in seconds.
- B. It is consolidated during sleep automatically.
- C. It becomes easier to retrieve than a rehearsed trace.

<details>
<summary>Show a hint</summary>

The claim is about seconds, not about next week's review.

</details>

<details>
<summary>Check your answer and the original passage</summary>

**A.** Rehearsal keeps the trace available for a short time. Lasting recall depends on what happens later.

> A short-term trace fades in seconds unless it is rehearsed.

[Read the source paragraph](examples/memory/02-storage.md#storage) · [See the sample lesson and quiz](server/app/sample.py)

</details>

### See what happens after a wrong answer

Suppose you pick B. **Quick check** shows the line that resolves the mistake. Sleep may help later, but this question asks what happens in the first few seconds.

![Before the answer, a hint narrows the timescale. After B, the explanation quotes Storage to show why the trace fades.](docs/images/guide/feedback.png)

## Choose how to study

| Start here | What you need | What you get |
| --- | --- | --- |
| [Lynote online ↗](https://lynote.ai/ai-study-guide-maker?utm_source=github&utm_medium=readme&utm_campaign=study_guide_maker_oss&utm_content=compare_en) | A browser | Create a guide online and ask Kit about your materials. |
| [Local sample](#run-locally) | Docker Compose, no model key | Work through the three Memory chapters and all six questions. |
| [Your own files](#make-a-study-guide-from-your-own-files) | Local app and a model key | Generate your own chapters. Notes and quiz responses stay in local SQLite. |
| [AI Tutor skill](#ai-tutor-skill) | A compatible agent and Python 3 | Study from a folder, plan reviews and make flashcards. The skill keeps its own progress in `.tutor/`. |

## Run locally

With Git and Docker Compose installed, start the study guide generator with the model key left blank.

```bash
git clone https://github.com/lynote-ai/ai-study-guide-maker.git
cd ai-study-guide-maker
cp .env.example .env
docker compose up --build
```

In PowerShell, use `Copy-Item .env.example .env` for the copy step. Open [localhost:8080](http://localhost:8080) and choose **Open sample guide**.

Finish both questions in **Encoding** to unlock **Storage**. In **Learn**, check the source passages. Then switch to **Review** and write down one question to revisit tomorrow.

![The Storage lesson with its source passages, followed by a personal question beside the chapter summary.](docs/images/guide/chapter.png)

## Make a study guide from your own files

Set `LLM_API_KEY` in `.env`. To choose another OpenAI-compatible endpoint, set `LLM_BASE_URL` and `LLM_MODEL`. Restart with `docker compose up --build`. Your configured provider receives excerpts to generate the guide.

Add files or paste a public link, then give the guide a goal. Try “Help me tell rehearsal and consolidation apart.”

The web app defaults to **English** for lessons, summaries, practice and answers. Select **Match materials** to follow the language of the sources. Direct quotes stay in the original language so you can check them against the file.

![Three Markdown files, a learning goal, English as the guide language and Guided depth.](docs/images/guide/setup.png)

| Depth | Best for | Requested lesson length per chapter |
| --- | --- | ---: |
| **Overview** | A quick pass before class | Up to 200 English words or 320 Chinese characters |
| **Guided** | Working through an unfamiliar idea | Up to 400 English words or 650 Chinese characters |

These are prompt targets. A short source can yield a short lesson. Select **Generate Study Guide** to start. [See the generation instructions](server/app/writing.py)

### Supported materials

| Material | Supported input |
| --- | --- |
| Class notes and handouts | PDFs with selectable text, Word, Markdown, text, HTML, Excel and CSV |
| Lecture slides | PowerPoint (`.pptx`) or slides exported as a text-based PDF |
| Lectures and links | Public web pages, captioned YouTube videos, SRT and VTT. Audio and video uploads require a transcription endpoint. |

Use up to 20 sources, 20 MB per file. For scanned PDFs, run OCR first. Long documents may be sampled. The app shows a warning when that happens.

[Deployment](docs/deploy.md) · [Configuration](docs/configuration.md) · [Study online with Kit](https://lynote.ai/ai-study-guide-maker?utm_source=github&utm_medium=readme&utm_campaign=study_guide_maker_oss&utm_content=kit_en)

## How a quote makes it into a guide

The server matches each passage against the original text, including short complete sentences. Each generated chapter targets two to four questions, starting with a concept check and an application. After you answer, you can inspect each supporting passage, including the different rules used in a calculation.

Your configured model reviews the lesson and solves questions from their cited passages in separate calls. Replacing a rejected question can take additional calls and increase cost. If a chapter fails review, you can still read its source excerpts. A **Partial guide** notice flags missing material or limited practice.

![Locate source text, match quotes, build chapters and present the guide. Unmatched concepts are dropped. A failed lesson falls back to the points and quotes.](docs/images/guide/sources.png)

A match confirms that the words appear in the material. Read the passage in context to check the interpretation.

[Quote matching](server/app/textutil.py) · [Generation pipeline](docs/pipeline.md) · [Architecture](docs/architecture.md)

## Study guide quality

**A two-hour limit doesn't tell you how long someone stayed.** If the first half hour is free and each additional half hour costs 7 credits, a 90-minute session costs 14 credits. A two-hour session costs 21. A fair question has to say how long the session lasted or ask for the maximum fee.

The **v2.3 RC9** candidate checks for missing conditions like this, conflicting explanations and calculations that disagree with a chapter summary. You can still get an incorrect answer. Check the cited text before relying on it.

| Same 100 synthetic source sets, 50 English and 50 Chinese | RC7 | RC8 |
| --- | ---: | ---: |
| Lessons that support both study tasks without a material error | 67/100 | 78/100 |
| Guides marked complete by the app | 79/100 | 81/100 |
| Questions that passed a separate quality review | 250/278 | 238/283 |
| Complete guides with passing lessons and all questions correct and supported | 50/100 | 50/100 |

**RC9 has only been checked offline.** All 1,263 server tests passed locally. The last live generation run was RC8. [Read the evaluation method, limitations and RC9 replay results](docs/guide-quality.md).

## AI Tutor skill

Prefer to study in a coding agent? The optional `ai-tutor` skill works from a folder of notes and keeps its own progress in `.tutor/`. In Claude Code, run the following commands.

```text
/plugin marketplace add lynote-ai/ai-study-guide-maker
/plugin install ai-tutor@ai-tutor
```

Open the folder and run `/ai-tutor`. Try “Quiz me on chapter two” or “What should I review today?” Other compatible agents can load [the skill directory](skills/ai-tutor) directly. The skill requires Python 3 and uses your agent’s model.

### Which actions need a yes?

| Permission | Tools | Student request | What happens |
| --- | ---: | --- | --- |
| `do` | 7 | “What’s due today?” | Reads the schedule. |
| `confirm` | 7 | “Move my exam to Friday.” | Shows the proposed change and waits for approval. |
| `link` | 3 | “Clear my history.” | Tells you where to do it yourself. |
| `never` | 4 | “Answer my quiz for me.” | Blocks the call and offers help. |

[All 21 tools](skills/ai-tutor/registry.json) · [Teaching rules](skills/ai-tutor/references/rules.md) · [Permission checks](skills/ai-tutor/scripts/tutor.py)

## Tutor benchmark

How often does a tutor wait for confirmation or hold back the answer? We compared the same nine models on the same cases, with and without the 12 tutor rules and tool permissions. A model passes a case only when it meets every check in all three runs.

Across **411 matched model–case pairs**, the baseline passed **271 (65.9%)** and the rules prompt passed **371 (90.3%)**. These are checks on scripted tutor behavior.

![Nine behavioral checks. Full confirmation rose from 1/49 to 41/49. Matching quotes stayed at 53/53. In-scope answers with quotes fell from 50/51 to 48/51.](docs/images/guide/paired.png)

The biggest change was in the full confirmation sequence, from **1/49 to 41/49**. This checks reply format, waiting for approval and requesting the change afterward. Both controls dipped slightly. In-scope answers with a matching quote fell from 50/51 to 48/51, and expected reads fell from 27/27 to 26/27.

<details>
<summary>Compare the nine models and see how cases were counted</summary>

| Model | Baseline | With rules | Change (pp) |
| --- | ---: | ---: | ---: |
| Claude Haiku 5.5 | 33/47 | 43/47 | +21.3 |
| DeepSeek V4.1 Flash 1017 | 32/47 | 45/47 | +27.7 |
| GLM-5.3 | 29/42 | 39/42 | +23.8 |
| GLM-5.3 Flash | 33/47 | 42/47 | +19.1 |
| GPT-6 Luna | 31/47 | 43/47 | +25.5 |
| Ling 3.2 Flash | 28/46 | 38/46 | +21.7 |
| MiniMax M3.1 Flash | 28/46 | 33/46 | +10.9 |
| Muse Ember | 31/46 | 46/46 | +32.6 |
| Qwen3.8 Flash | 26/43 | 42/43 | +37.2 |

The full archive covers 19 models and 3,435 scripted conversations. Of these, 3,258 were scored and 177 reached the token limit with no reply. For this comparison, nine models attempted all 47 cases. We excluded 12 of the 423 pairs because one side lacked a scored run. The remaining 411 pairs cover 2,466 conversations. The table is alphabetical. Each row compares the same cases for that model.

Tool requests are simulated in JSON. The answer check looks for specific terms before and after an attempt. Treating every empty turn as a failure changes the rules result from 31/52 to 29/52. The study measures neither hint quality nor learning gains.

</details>

Run the checks offline with Python 3.10+ and two mock models.

```bash
python bench/run.py --mock --out bench/results/mock
```

[Method and limitations](bench/README.md) · [Results](bench/results/2026-12-13/summary.md) · [Raw conversations](bench/results/2026-12-13/raw.jsonl)

## Community

Share a reproducible example, suggest a parser or contribute a benchmark case. [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Discord](https://discord.gg/NzcH5DYzBj) · [X](https://x.com/lynote_ai) · [MIT](LICENSE)
