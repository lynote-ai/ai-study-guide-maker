# Study guide quality

[中文说明](#中文说明) · [Generation pipeline](pipeline.md) · [Server tests](../server/tests/)

A guide can contain exact quotations and still teach the wrong rule. We check delivery, lessons and practice separately, then count guides that pass all three checks.

## Live generation on a fixed development set

We generated one guide per version for each of 100 synthetic source sets, 50 in English and 50 in Chinese. Both rounds used DeepSeek V4 Flash via DeepInfra on OpenRouter. The generator did not receive the evaluation answer keys or scoring rubrics. The first 36 high-risk inputs count once in the 100. Each round also passed 28 of 28 separate controls.

| Measure | RC7 | RC8 |
| --- | ---: | ---: |
| App marked the guide complete | 79/100 | 81/100 |
| Lesson and summary passed | 67/100 | 78/100 |
| Guides with a substantive lesson error | 19/100 | 13/100 |
| At least one application question | 94/100 | 96/100 |
| Questions with one defensible answer matching the key | 271/278 | 262/283 |
| Questions passing the full review | 250/278 (89.93%) | 238/283 (84.10%) |
| Complete guides with every question passing | 62/100 | 53/100 |
| Complete guides passing both lesson and practice review | 50/100 | 50/100 |

- **Delivery.** A usable partial guide can still show a warning about missing content or limited practice. Only guides marked complete count here.
- **Lessons.** A separate AI assessment used the lesson and summary to answer two local tasks about applying a concept and recognizing its limits. Both had to be supported without a substantive error. The assessor could use the facts in the task and ordinary arithmetic. It could not use the quiz or source excerpts to fill in missing instruction.
- **Practice.** Each item needs a unique, supported answer, sound reasoning and relevant evidence. The assessment also examines hints. A possible answer giveaway in RC8 was tracked separately for comparability. Counting it as a failure would lower the combined result to 49/100.
- **Combined.** A complete guide must pass the lesson check and include at least one question, with every question passing. The 50 passing guides changed between versions. Across the same inputs, 33 passed twice, 17 improved, 17 regressed and 33 failed twice.

RC8 delivered more complete guides, but 13 of the 81 included a questionable answer key or an ambiguous question. Of the 45 questions that failed, 21 had a key or ambiguity problem and 24 had other issues with explanations, evidence or hints. The run stopped below the targets of 90 complete guides and 90% passing questions. Fresh materials and concurrent load were not evaluated in that round.

These are development results from single generations and AI review. They cannot establish learning gains, production reliability or performance on unseen materials. The [AI Tutor benchmark](../bench/README.md) measures a different task involving tool permissions.

## RC9 offline checks

The local server suite passed 1,263 tests. Replaying 2,102 earlier questions introduced no new blocks among the 1,705 previously accepted items. Of the 45 failed RC8 questions, RC9 flagged 10 for replacement, edited 5 and left 30 unchanged. A blocked item still needs a good replacement. We have no fresh RC9 generation score.

To run the server suite from the repository root in a Python 3.12 environment, without a model key, use these commands.

```sh
cd server
python -m pip install -r requirements.txt
python -m pytest
```

The tests exercise the checks in this repository. They do not recreate the model calls or the separate assessments above.

## 中文说明

RC7 和 RC8 分别用同一批 100 份合成材料各生成一次，中英文各 50 份。模型为经 OpenRouter 调用、由 DeepInfra 托管的 DeepSeek V4 Flash。标准答案和评分表保留在本地。先测的 36 份高风险材料已计入总数，另做的 28 项对照在两轮均通过。

- **交付**只统计系统标为完整的指南。标为部分完成的指南仍可阅读已保留的材料。
- **正文**由独立 AI 评阅。只读讲解和小结，结合题设和常规计算，能否完成应用与边界判断两项任务，且没有实质误导。不能靠练习题或引文补足讲解。
- **练习**检查标答是否唯一且有依据，解析、引文和提示是否合理。两轮题量不同，分母按各自实际生成的题数计算。
- **整份通过**要求交付完整、正文通过、至少有一道练习且所有练习通过。两轮各有 50 份通过，其中 33 份连续通过，17 份新增通过，17 份退步，33 份两轮都未通过。

RC8 的正文通过数从 67 份升至 78 份，但练习通过率从 89.93% 降至 84.10%。81 份完整指南中有 13 份存在标答或题意风险。45 道未通过练习中，21 道存在标答错误或多解，24 道涉及解析、依据或提示。另有一条可能泄答的提示沿用原口径单列，若计入失败，整份通过数会降至 49 份。完整交付和练习通过率均未达到 90% 目标，本轮未测试新材料和并发负载。

RC9 仅完成本地验证，1,263 项服务端测试通过。回放历史 2,102 道题时，原先通过的 1,705 道题没有新增拦截。RC8 的 45 道未通过练习中，10 道被拦下待补题，5 道被改写，30 道没有变化。拦截和改写后的结果仍需重新生成验证。

这些数据来自合成材料、单次生成和 AI 评阅，不能推断真实学生的学习效果、线上稳定性或新材料表现。上面的命令可在本地运行服务端测试。单独的[导师行为评测](../bench/README.md)用于检查工具权限。
