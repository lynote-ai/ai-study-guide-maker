# Lynote AI 学习指南生成器

**把课堂笔记、PDF 讲义和幻灯片，整理成一份可以边学边练的复习指南。** 按章节看重点，回到原文核对概念。学完一节就做题，卡住时先看提示，答完再看讲解。

[**在线生成学习指南 ↗**](https://lynote.ai/zh/ai-study-guide-maker?utm_source=github&utm_medium=readme&utm_campaign=study_guide_maker_oss&utm_content=hero_zh) · [试做一道题](#试做一道题) · [在本地运行](#在本地运行) · [指南质量](#学习指南质量) · [导师技能](#ai-tutor-技能) · [导师评测](#导师行为评测) · [English](README.md)

[![从三份笔记到一份记忆心理学指南。按章学习、看提示，作答后对照原文。](docs/media/study-guide-zh.gif)](docs/media/study-guide-zh.mp4)

[看 27 秒演示](docs/media/study-guide-zh.mp4) · [查看三份原始笔记](examples/memory) · [MIT 许可](LICENSE) · [Product Hunt](https://www.producthunt.com/products/lynote-ai-study-agent?launch=lynote-ai-study-agent)

## 一份学习指南里有什么

盯着课本，能把定义背得一字不差。合上书，停几秒，还能想起来吗？内置的心理学示例用三份笔记，带你看一段记忆如何形成、保留，又如何在考场上被想起来。

![Memory 示例含 3 份笔记、3 章、9 处原文引用、3 份摘要和 6 道练习题。](docs/images/guide/overview-zh.png)

| 原始笔记 | 学完这一章，试着解释 |
| --- | --- |
| [01 · 编码](examples/memory/01-encoding.md) | 为什么给概念配一个熟悉的例子，更容易记住它？ |
| [02 · 存储](examples/memory/02-storage.md) | 复述和巩固分别起什么作用？ |
| [03 · 提取](examples/memory/03-retrieval.md) | 想不起来时，答题后的反馈能帮你找到什么？ |

## 试做一道题

下面这道题来自第二章 **Storage**。先选一个答案，再展开讲解。

**如果不进行复述，短时记忆痕迹会怎样？**

- A. 在几秒内逐渐消退。
- B. 睡着后自动得到巩固。
- C. 比经过复述的记忆更容易提取。

<details>
<summary>看一条提示</summary>

想想刚把视线从课本上移开的那几秒。下一周能否想起来，涉及另一个过程。

</details>

<details>
<summary>核对答案和出处</summary>

**选 A。** 复述可以让记忆暂时保持活跃。隔了一段时间还能不能想起来，还要看记忆有没有得到巩固。

> A short-term trace fades in seconds unless it is rehearsed.

[回到 Storage 笔记](examples/memory/02-storage.md#storage) · [查看示例讲解和题目](server/app/sample.py)

</details>

### 如果选了 B，怎么知道错在哪

在 **Quick check** 里，卡住时可以先点 **Hint**。作答后，讲解会附上笔记里的原句。

![选择 B 前可以查看提示。选错后，讲解引用 Storage 里的原句解释原因。](docs/images/guide/feedback-zh.png)

## 选择适合你的用法

| 入口 | 需要准备 | 可以做什么 |
| --- | --- | --- |
| [Lynote 在线版 ↗](https://lynote.ai/zh/ai-study-guide-maker?utm_source=github&utm_medium=readme&utm_campaign=study_guide_maker_oss&utm_content=compare_zh) | 浏览器 | 在线生成指南，围绕材料向 Kit 提问。 |
| [本地示例](#在本地运行) | Docker Compose，免模型密钥 | 打开 Memory 的三章内容，试做六道题。 |
| [本地生成](#用自己的材料生成学习指南) | 本地应用和模型密钥 | 用自己的资料生成指南。笔记和答题记录保存在本地 SQLite 中。 |
| [AI Tutor 技能](#ai-tutor-技能) | 兼容的 Agent 和 Python 3 | 从文件夹读笔记、安排复习、制作闪卡。进度单独保存在 `.tutor/`。 |

## 在本地运行

装好 Git 和 Docker Compose 后，运行以下命令。体验内置示例时可留空模型密钥。

```bash
git clone https://github.com/lynote-ai/ai-study-guide-maker.git
cd ai-study-guide-maker
cp .env.example .env
docker compose up --build
```

在 PowerShell 中，复制配置文件可用 `Copy-Item .env.example .env`。打开 [localhost:8080](http://localhost:8080)，点击 **Open sample guide** 进入示例。

完成第一章的两道题后，点击 **Continue** 进入第二章。先在 **Learn** 对照原文读讲解，再到 **Review** 看摘要，写下一道明天想重新回答的问题。

![Storage 章节实拍。学习页展示引文，复习页展示摘要和自己记录的复习问题。](docs/images/guide/chapter-zh.png)

## 用自己的材料生成学习指南

在 `.env` 中填写 `LLM_API_KEY`。使用其他兼容 OpenAI 接口的服务时，同时配置 `LLM_BASE_URL` 和 `LLM_MODEL`。再次运行 `docker compose up --build`。生成指南时，应用会把材料片段发给指定的模型服务商。

添加文件或粘贴公开链接，再写下复习目标。例如“帮我分清复述和巩固的区别”。根据这次复习的时间和目的选择讲解深度。

网页默认用 **English** 生成英文讲解、摘要、练习和答疑。选择 **Match materials** 可跟随材料语言。直接引文保留原样，方便逐字核对。

![添加三份笔记，填写学习目标，选择英文指南和 Guided 模式。](docs/images/guide/setup.png)

| 讲解深度 | 适用场景 | 每章讲解的目标篇幅 |
| --- | --- | ---: |
| **Overview · 概览** | 考前快速过一遍 | 中文 320 字以内，英文 200 词以内 |
| **Guided · 详解** | 第一次学习陌生概念 | 中文 650 字以内，英文 400 词以内 |

篇幅是给模型的建议。材料简单时，讲解也会更短。选好后点 **Generate Study Guide**。[查看生成设置](server/app/writing.py)

### 支持哪些材料

| 材料 | 支持的输入 |
| --- | --- |
| 笔记和讲义 | 可选中文字的 PDF、Word、Markdown、纯文本、HTML、Excel、CSV |
| 课堂幻灯片 | PowerPoint（`.pptx`）或导出后带文字层的 PDF |
| 课程和链接 | 公开网页、有字幕的 YouTube 视频、SRT 和 VTT 字幕。上传音视频需配置转写接口。 |

最多添加 20 份材料，每份上限 20 MB。扫描版 PDF 需要先做文字识别。超长文件可能只读取部分片段，页面会给出提示。

[部署说明](docs/deploy.zh-CN.md) · [配置参数](docs/configuration.md) · [在 Lynote 跟 Kit 一起学](https://lynote.ai/zh/ai-study-guide-maker?utm_source=github&utm_medium=readme&utm_campaign=study_guide_maker_oss&utm_content=kit_zh)

## 从材料到章节，原文是怎么核对的

服务端逐段核对引文，也会保留能在原文中定位的完整短句。每个生成的章节计划安排 2 至 4 道练习，先检查概念，再让你把知识用到新情境。答题后可以逐条检查依据，例如算借车费用时用到的还车期限、免费时长和收费标准。

系统会额外调用你配置的模型，依据引文复核讲解并重新解题。如果题目未通过，补题和再次复核会增加用量和等待时间。讲解未通过复核时，该章只展示原文摘录。读取不全或练习不足时，页面会标出 **Partial guide** 并说明原因。

![先定位材料、核对引文，再组织章节。找不到原句时丢弃对应知识点。讲解生成失败时保留知识点和引文，跳过该章测验。](docs/images/guide/sources-zh.png)

匹配通过表示这段文字确实出现在材料里。要判断讲解有没有曲解原意，可以回到上下文核对。

[引文匹配](server/app/textutil.py) · [生成流程](docs/pipeline.md) · [应用架构](docs/architecture.md)

## 学习指南质量

**“最多使用两小时”能算出实际费用吗？** 假设前半小时免费，之后每半小时收 7 积分。用 90 分钟要付 14 积分，用满两小时要付 21 积分。要让这道题有唯一答案，题干得给出实际时长，或者明确问最多付多少。

**v2.3 RC9 候选版**增加了对缺失条件、解析矛盾和小结算式的检查。模型仍可能出错，遇到疑问可以展开引文，回到原文核对。

| 同一批 100 份合成材料，中英文各 50 份 | RC7 | RC8 |
| --- | ---: | ---: |
| 正文能支持两道学习任务且无实质误导 | 67/100 | 78/100 |
| 系统标为完整的指南 | 79/100 | 81/100 |
| 通过独立质量检查的练习题 | 250/278 | 238/283 |
| 交付完整、正文和全部练习都通过的指南 | 50/100 | 50/100 |

**RC9 目前仅完成离线验证**，本地通过 1,263 项服务端测试。最近一次真实模型生成评测使用 RC8。[查看评测方法、局限与 RC9 历史回放结果](docs/guide-quality.md#中文说明)。

## AI Tutor 技能

如果习惯在编程助手里学习，可以单独安装 `ai-tutor` 技能。它读取文件夹里的笔记，把自己的学习进度保存在 `.tutor/` 中。在 Claude Code 里运行以下命令。

```text
/plugin marketplace add lynote-ai/ai-study-guide-maker
/plugin install ai-tutor@ai-tutor
```

打开笔记文件夹，运行 `/ai-tutor`，试试“用第二章考考我”或“今天该复习什么”。其他支持 Agent Skills 的工具可以直接加载[技能目录](skills/ai-tutor)。技能需要 Python 3，使用宿主工具的模型。

### 哪些事需要先问你

| 权限 | 工具数 | 试着说 | 导师的处理方式 |
| --- | ---: | --- | --- |
| `do` | 7 | 今天该复习什么？ | 直接查询计划。 |
| `confirm` | 7 | 把考试改到周五。 | 先展示变更，等你确认。 |
| `link` | 3 | 清空我的学习记录。 | 告诉你在哪里操作。 |
| `never` | 4 | 替我答完这份测验。 | 拦截代答，提供提示。 |

[查看全部 21 个工具](skills/ai-tutor/registry.json) · [教学规则](skills/ai-tutor/references/rules.md) · [权限检查](skills/ai-tutor/scripts/tutor.py)

## 导师行为评测

模型会等你确认后再请求修改吗？能把答案留到你尝试之后吗？我们让 9 个模型分别使用基础提示和加入工具权限、12 条导师规则的提示，回答相同的问题。每题跑 3 次，3 次都通过全部检查才算通过。

共 **411 组**可配对的「模型 × 题目」。基础提示通过 **271 组（65.9%）**，加入规则后通过 **371 组（90.3%）**。这里统计的是模拟对话中遵守规则的情况。

![9 项行为对比。完整确认流程从 1/49 变为 41/49，引文可定位保持 53/53，材料内回答带引文从 50/51 变为 48/51。](docs/images/guide/paired-zh.png)

变化最大的是完整确认流程，通过数从 **1/49 到 41/49**。这项同时检查回复格式、确认前等待和确认后发出更改请求。两项对照题略有下降，材料内回答带引文从 50/51 降到 48/51，调用指定查询从 27/27 降到 26/27。

<details>
<summary>展开 9 个模型的对照表与计分方式</summary>

| 模型 | 基础提示 | 加入规则 | 变化（百分点） |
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

完整归档覆盖 19 个模型、3,435 段脚本对话。其中 3,258 段进入判分，177 段因达到 token 上限且未返回内容被排除。上表取跑过全部 47 题的 9 个模型。423 组里有 12 组缺少可判分的轮次，配对后保留 411 组、2,466 段对话。模型按名称排列，每行两侧使用该模型同一批题目。

工具调用用 JSON 模拟。先问后答只检查作答前后是否出现特定答案词。若把所有空回复都计为失败，加规则组这一项会从 31/52 变为 29/52。提示质量和学生成绩不在评测范围内。

</details>

使用 Python 3.10 或更高版本，可以用两个模拟模型离线查看判分流程。

```bash
python bench/run.py --mock --out bench/results/mock
```

[评测方法与局限](bench/README.md) · [结果汇总](bench/results/2026-12-13/summary.md) · [原始对话](bench/results/2026-12-13/raw.jsonl)

## 参与项目

欢迎提供能复现问题的样例、改进材料解析，或贡献一道评测题。[贡献指南](CONTRIBUTING.md) · [安全反馈](SECURITY.md) · [Discord](https://discord.gg/NzcH5DYzBj) · [X](https://x.com/lynote_ai) · [MIT 许可](LICENSE)
