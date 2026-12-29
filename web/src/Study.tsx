import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { Link, useParams } from "react-router-dom";
import remarkGfm from "remark-gfm";
import { api, ApiError } from "./api";
import { Chapter, Course, PRODUCT_URL } from "./types";

const STAGES = [
  ["read", "Read materials"],
  ["extract", "Extract concepts"],
  ["arrange", "Arrange chapters"],
  ["write", "Write lessons and quizzes"],
] as const;

type Draft = {
  saved: string;
  text: string;
  saving: boolean;
  error: string;
  timer?: number;
};

// One queue per chapter. Only edited drafts are sent, even when blur follows autosave.
function useNotes(courseId: string, chapter?: Chapter) {
  const drafts = useRef(new Map<string, Draft>());
  const [, redraw] = useReducer((n: number) => n + 1, 0);
  const entry = chapter && drafts.current.get(chapter.id);

  async function save(id: string, draft: Draft) {
    window.clearTimeout(draft.timer);
    if (draft.saving || draft.saved === draft.text || draft.text.length > 8000) return;
    const text = draft.text;
    draft.saving = true;
    draft.error = "";
    redraw();
    try {
      await api(`/api/courses/${courseId}/chapters/${id}/note`, {
        method: "PUT",
        body: JSON.stringify({ text, previous_text: draft.saved }),
        keepalive: true,
      });
      draft.saved = text;
    } catch (err) {
      draft.error = err instanceof ApiError ? err.message : "Could not save your note. Your draft is still here.";
    } finally {
      draft.saving = false;
      redraw();
    }
    if (!draft.error && draft.text !== text) void save(id, draft);
  }

  function edit(text: string) {
    if (!chapter) return;
    const draft: Draft = drafts.current.get(chapter.id) ?? { saved: chapter.note, text, saving: false, error: "" };
    draft.text = text;
    draft.error = "";
    drafts.current.set(chapter.id, draft);
    window.clearTimeout(draft.timer);
    draft.timer = window.setTimeout(() => void save(chapter.id, draft), 300);
    redraw();
  }

  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if ([...drafts.current.values()].some((draft) => draft.saving || draft.text !== draft.saved)) {
        event.preventDefault();
        event.returnValue = true;
      }
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, []);

  return {
    text: entry?.text ?? chapter?.note ?? "",
    error: entry && entry.text.length > 8000 ? "Shorten your note to 8,000 characters to save it." : entry?.error,
    status: !entry ? "" : entry.saving || entry.text !== entry.saved ? "Saving…" : "Saved",
    edit,
    flush: () => { if (entry && chapter) void save(chapter.id, entry); },
  };
}

function Quality({ course }: { course: Course }) {
  const sources = course.quality.sources ?? [];
  const warnings = course.quality.warnings?.length
    ? course.quality.warnings
    : course.warning ? [course.warning] : [];
  const partial = course.stage === "partial";
  const degraded = course.quality.degraded_chapters ?? [];
  return (
    <>
      {(partial || warnings.length > 0) && (
        <div className="banner warning" role="status">
          {partial && <strong>Partial guide</strong>}
          {warnings.length > 0 && <p>{warnings[0]}</p>}
          {degraded.length > 0 && <p>Chapters with limited content or practice: {degraded.join(", ")}.</p>}
          {warnings.length > 1 && (
            <details>
              <summary>{warnings.length - 1} more {warnings.length === 2 ? "limitation" : "limitations"}</summary>
              {warnings.slice(1).map((warning, index) => <p key={index}>{warning}</p>)}
            </details>
          )}
        </div>
      )}
      {sources.length > 0 && (
        <details className="banner coverage">
          <summary>Source coverage · {sources.length} {sources.length === 1 ? "file or link" : "files or links"}</summary>
          <p>Selected passages are text segments sent for extraction, out of all parsed segments. Counts do not measure page coverage or comprehension.</p>
          <table>
            <thead><tr><th>Source</th><th>Selected / parsed</th><th>Key points</th></tr></thead>
            <tbody>
              {sources.map((source, index) => (
                <tr key={index}>
                  <td>{source.name}</td>
                  <td>{source.selected} / {source.spans}</td>
                  <td>{source.points}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </>
  );
}

export function Study() {
  const { courseId = "" } = useParams();
  return <StudyGuide key={courseId} courseId={courseId} />;
}

type Tab = "learn" | "review" | "check";

function StudyGuide({ courseId }: { courseId: string }) {
  const [course, setCourse] = useState<Course | null>(null);
  const [loadError, setLoadError] = useState("");
  const [chapterId, setChapterId] = useState("");
  const [tab, setTab] = useState<Tab>("learn");
  const [configured, setConfigured] = useState(false);
  const generation = useRef(0);

  const reload = useCallback(async () => {
    const request = ++generation.current;
    const next = await api<Course>(`/api/courses/${courseId}`);
    if (request !== generation.current) return;
    setCourse(next);
    setLoadError("");
  }, [courseId]);

  useEffect(() => {
    void reload().catch((err: unknown) => setLoadError(err instanceof Error ? err.message : "Could not load this study guide."));
    void api<{ llm_configured: boolean }>("/api/health").then((health) => setConfigured(health.llm_configured)).catch(() => setConfigured(false));
  }, [reload]);

  useEffect(() => {
    if (course?.status !== "generating") return;
    let cancelled = false;
    async function poll() {
      try {
        await reload();
      } catch {
        if (cancelled) return;
        setLoadError("Could not check progress. Retrying…");
        timer = window.setTimeout(poll, 3000);
      }
    }
    let timer = window.setTimeout(poll, 1200);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [course, reload]);

  const chapter = course?.chapters.find((item) => item.id === chapterId) || course?.chapters[0];
  const note = useNotes(courseId, chapter);
  useEffect(() => {
    if (!chapter?.unlocked || chapter.opened) return;
    void api(`/api/courses/${courseId}/chapters/${chapter.id}/open`, { method: "POST" })
      .then(reload)
      .catch(() => setLoadError("Could not record the opened chapter. Refresh to try again."));
  }, [chapter?.id, chapter?.opened, chapter?.unlocked, courseId, reload]);

  if (loadError && !course) {
    return (
      <div className="page">
        <p className="banner error">{loadError}</p>
        <Link to="/">Back to study guides</Link>
      </div>
    );
  }
  if (!course) return <div className="page"><p className="muted">Loading your study guide…</p></div>;

  const next = course.chapters.find((item) => chapter && item.position === chapter.position + 1 && item.unlocked);
  const opened = course.chapters.filter((item) => item.opened).length;
  return (
    <div className="page study-page">
      <div className="study-top">
        <Link className="text-link" to="/">Study guides</Link>
        <div>
          <h1>{course.title}</h1>
          <p>{course.status === "ready" && course.overview || course.goal}</p>
        </div>
        <div className="progress-pill">
          {course.status === "ready" ? (
            <>
              <span>{opened} / {course.chapter_count} opened</span>
              <span>{course.quiz_count ? `${course.quizzes_answered} / ${course.quiz_count} quizzes` : "No quizzes"}</span>
              {course.questions_answered > 0 && <span>{course.questions_correct} / {course.questions_answered} correct</span>}
            </>
          ) : course.status === "failed" ? "Stopped" : `${course.progress}%`}
        </div>
      </div>
      {loadError && <p className="banner error" role="alert">{loadError}</p>}
      <Quality course={course} />
      {course.sample && !configured && (
        <p className="banner">
          This sample guide uses three notes on memory. To make your own guide, set <code>LLM_API_KEY</code>{" "}
          or <a href={PRODUCT_URL}>try Lynote online</a>.
        </p>
      )}

      {course.status !== "ready" ? (
        <Progress course={course} onRetry={() => {
          void api(`/api/courses/${course.id}/retry`, { method: "POST" }).then(reload)
            .catch((err) => setLoadError(err instanceof ApiError ? err.message : "Could not retry."));
        }} />
      ) : (
        <div className="workspace">
          <aside className="path">
            <h2>Chapters</h2>
            <ol>
              {course.chapters.map((item) => (
                <li key={item.id}>
                  <button
                    className={`${item.id === chapter?.id ? "current" : ""} ${item.unlocked ? "" : "locked"}`}
                    disabled={!item.unlocked}
                    onClick={() => setChapterId(item.id)}
                  >
                    <span>{item.position}</span>
                    <strong>{item.title}</strong>
                    <em>{item.quiz_answered ? "Checked" : !item.unlocked ? "Locked" : item.has_quiz ? "Open" : "Reading only"}</em>
                  </button>
                </li>
              ))}
            </ol>
          </aside>
          {chapter && chapter.unlocked ? (
            <ChapterView
              key={chapter.id}
              courseId={courseId}
              chapter={chapter}
              tab={tab}
              setTab={setTab}
              note={note}
              configured={configured}
              reload={reload}
              onContinue={next ? () => { setChapterId(next.id); setTab("learn"); } : undefined}
            />
          ) : (
            <section className="panel">
              <h2>This chapter is still locked</h2>
              <p>Finish the previous chapter first.</p>
            </section>
          )}
        </div>
      )}
    </div>
  );
}

function Progress({ course, onRetry }: { course: Course; onRetry: () => void }) {
  const active = STAGES.findIndex(([id]) => id === course.stage);
  return (
    <section className="panel progress-panel">
      <h2>{course.status === "failed" ? "Generation stopped" : "Building your study guide"}</h2>
      <p>{course.message}</p>
      <div className="bar" role="progressbar" aria-label="Generation progress" aria-valuenow={course.progress} aria-valuemin={0} aria-valuemax={100}>
        <span style={{ width: `${course.progress}%` }} />
      </div>
      <ol className="stepper">
        {STAGES.map(([id, label], index) => (
          <li key={id} className={index < active ? "done" : index === active ? "now" : ""}>
            {label}
          </li>
        ))}
      </ol>
      {course.status === "failed" && (
        <button className="button" onClick={onRetry}>
          Try again
        </button>
      )}
    </section>
  );
}

function ChapterView(props: {
  courseId: string;
  chapter: Chapter;
  tab: Tab;
  setTab: (tab: Tab) => void;
  note: ReturnType<typeof useNotes>;
  configured: boolean;
  reload: () => Promise<void>;
  onContinue?: () => void;
}) {
  const { chapter, courseId, note } = props;
  const [hintIndex, setHintIndex] = useState<number | null>(null);
  const [question, setQuestion] = useState("");
  const [reply, setReply] = useState("");
  const [asking, setAsking] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const pendingIndex = chapter.questions.findIndex((item) => !item.answered);
  const visible = pendingIndex === -1 ? chapter.questions : chapter.questions.slice(0, pendingIndex + 1);

  async function answer(index: number, optionId: string) {
    if (submitting) return;
    setSubmitting(true);
    setError("");
    try {
      await api(`/api/courses/${courseId}/chapters/${chapter.id}/quiz`, {
        method: "POST",
        body: JSON.stringify({ question_index: index, option_id: optionId }),
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not confirm your answer.");
    } finally {
      await props.reload().catch(() => setError("Refresh to see your latest answers."));
      setSubmitting(false);
    }
  }

  async function ask() {
    setAsking(true);
    setReply("");
    try {
      const result = await api<{ reply: string }>(`/api/courses/${courseId}/ask`, {
        method: "POST",
        body: JSON.stringify({ chapter_id: chapter.id, question }),
      });
      setReply(result.reply);
    } catch (err) {
      setReply(err instanceof ApiError ? err.message : "The tutor could not answer.");
    } finally {
      setAsking(false);
    }
  }

  return (
    <section className="reader">
      <div className="tabs" role="tablist" aria-label="Chapter activities">
        {(["learn", "review", "check"] as const).map((id) => (
          <button key={id} role="tab" aria-selected={props.tab === id} className={props.tab === id ? "on" : ""} onClick={() => props.setTab(id)}>
            {id === "learn" ? "Learn" : id === "review" ? "Review" : "Quick check"}
          </button>
        ))}
      </div>

      {props.tab === "learn" && (
        <>
          <article className="lesson">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{chapter.lesson_md}</ReactMarkdown>
          </article>
          <div className="citations">
            <h3>Sources</h3>
            {chapter.citations.map((citation, index) => (
              <blockquote key={`${citation.locator}-${index}`}>
                <p>{citation.quote}</p>
                <footer>{citation.source_name} · {citation.locator}</footer>
              </blockquote>
            ))}
          </div>
        </>
      )}

      {props.tab === "review" && (
        <div className="review">
          <article className="lesson">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{chapter.summary_md}</ReactMarkdown>
          </article>
          <label className="notes">
            Your notes
            <textarea
              value={note.text}
              onChange={(event) => note.edit(event.target.value)}
              onBlur={note.flush}
              aria-invalid={!!note.error}
              placeholder="Keep a reminder beside this chapter."
            />
          </label>
          <div className="note-status" role="status">
            <span>{note.text.length.toLocaleString()} / 8,000</span>
            {note.error ? (
              <span className="note-error">
                {note.error}{" "}
                {note.text.length <= 8000 && <button className="text-link" onClick={note.flush}>Retry save</button>}
              </span>
            ) : <span>{note.status}</span>}
          </div>
        </div>
      )}

      {props.tab === "check" && (
        <div className="quiz">
          {error && <p className="banner error" role="alert">{error}</p>}
          {visible.length === 0 ? (
            <p>This chapter has no quiz. Review the source passages in Learn, then continue when ready.</p>
          ) : (
            visible.map((current, index) => (
            <article key={index}>
              <p className="question-kind">
                {chapter.questions.length > 1 && `Question ${index + 1} of ${chapter.questions.length} · `}
                {current.kind === "application" ? "Apply the idea" : "Recall"}
              </p>
              <h3>{current.stem}</h3>
              <div className="options">
                {current.options.map((option) => {
                  const revealed = current.answered;
                  const chosen = current.choice === option.id;
                  const right = revealed && option.id === current.correct_id;
                  return (
                    <button
                      key={option.id}
                      className={`option ${chosen ? "chosen" : ""} ${right ? "right" : ""}`}
                      disabled={current.answered || submitting}
                      onClick={() => void answer(index, option.id)}
                    >
                      {option.text}
                    </button>
                  );
                })}
              </div>
              {!current.answered && current.hint && (
                <button className="text-link hint" type="button" onClick={() => setHintIndex(hintIndex === index ? null : index)}>
                  {hintIndex === index ? "Hide hint" : "Hint"}
                </button>
              )}
              {hintIndex === index && !current.answered && <p className="hint-copy">{current.hint}</p>}
              {current.answered && (
                <div className={`result ${current.correct ? "good" : "miss"}`}>
                  <strong>{current.correct ? "That matches the source." : "Not quite. The source says otherwise."}</strong>
                  <p>{current.explanation}</p>
                  {current.evidence.map((source, citationIndex) => (
                    <blockquote key={citationIndex}>
                      <p>{source.quote}</p>
                      <footer>{source.source_name} · {source.locator}</footer>
                    </blockquote>
                  ))}
                </div>
              )}
            </article>
            ))
          )}
          {chapter.cleared && (props.onContinue ? (
            <button className="button" onClick={props.onContinue}>Continue</button>
          ) : (
            <button className="button" onClick={() => props.setTab("review")}>Review this chapter</button>
          ))}
        </div>
      )}

      <form
        className="ask"
        onSubmit={(event) => {
          event.preventDefault();
          if (!asking && question.trim()) void ask();
        }}
      >
        <h3>Ask about this chapter</h3>
        {props.configured ? (
          <>
            <textarea
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="Ask something the chapter can answer from its sources."
            />
            <button className="button ghost" disabled={asking || !question.trim()}>
              {asking ? "Thinking" : "Ask"}
            </button>
            {reply && <p className="reply">{reply}</p>}
          </>
        ) : (
          <p>
            Set <code>LLM_API_KEY</code> to ask questions here, or{" "}
            <a href={PRODUCT_URL}>use Kit with your materials on Lynote</a>.
          </p>
        )}
      </form>
    </section>
  );
}
