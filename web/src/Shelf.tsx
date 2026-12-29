import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError } from "./api";
import { CourseSummary, PRODUCT_URL, ShelfItem } from "./types";

export function Shelf() {
  const navigate = useNavigate();
  const [items, setItems] = useState<ShelfItem[]>([]);
  const [courses, setCourses] = useState<CourseSummary[]>([]);
  const [configured, setConfigured] = useState(false);
  const [goal, setGoal] = useState("");
  const [guideLanguage, setGuideLanguage] = useState("en");
  const [depth, setDepth] = useState<"guided" | "overview">("guided");
  const [link, setLink] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [dragging, setDragging] = useState(false);

  async function refresh() {
    const [health, shelf, history] = await Promise.all([
      api<{ llm_configured: boolean }>("/api/health"),
      api<{ items: ShelfItem[] }>("/api/shelf"),
      api<{ courses: CourseSummary[] }>("/api/courses"),
    ]);
    setConfigured(health.llm_configured);
    setItems(shelf.items);
    setCourses(history.courses);
  }

  useEffect(() => {
    void refresh().catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not reach the API."));
  }, []);

  async function run(label: string, work: () => Promise<void>) {
    setError("");
    setBusy(label);
    try {
      await work();
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : "Something went wrong.");
      await refresh().catch(() => undefined);
    } finally {
      setBusy("");
    }
  }

  function openSample() {
    void run("Opening sample guide", async () => {
      const created = await api<{ id: string }>("/api/courses/sample", { method: "POST" });
      navigate(`/course/${created.id}`);
    });
  }

  async function upload(files: FileList | File[]) {
    const list = [...files];
    if (!list.length) return;
    const body = new FormData();
    list.forEach((file) => body.append("files", file));
    await run("Reading files", async () => {
      await api("/api/shelf/upload", { method: "POST", body });
    });
  }

  return (
    <div className="page">
      <section className="hero">
        <p className="eyebrow">AI Study Guide Maker</p>
        <h1>Turn your notes into a study guide.</h1>
        <p className="lede">
          Review key concepts by chapter, check the original passages, and test yourself with practice
          questions. Prefer to work online?{" "}
          <a href={PRODUCT_URL}>Create a guide on Lynote</a>.
        </p>
      </section>

      {!configured && (
        <p className="banner">
          The sample guide works without a model key. To use your own materials, set{" "}
          <code>LLM_API_KEY</code> in <code>.env</code> and start the server again.{" "}
          {items.length > 0 && <button className="text-link" disabled={!!busy} onClick={openSample}>Open sample guide</button>}
        </p>
      )}
      {error && <p className="banner error">{error}</p>}

      <section className={`shelf ${dragging ? "dragging" : ""}`}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          if (event.dataTransfer.files.length) void upload(event.dataTransfer.files);
        }}
      >
        <div className="shelf-head">
          <div>
            <h2>Add your materials</h2>
            <p>Drop files here or paste a link below. All sources go into one guide.</p>
          </div>
          <div className="row">
            {items.length > 0 && (
              <label className="button ghost">
                Add files
                <input
                  type="file"
                  multiple
                  hidden
                  onChange={(event) => {
                    if (event.target.files) void upload(event.target.files);
                    event.target.value = "";
                  }}
                />
              </label>
            )}
            <span className="count">{items.length} / 20 sources</span>
          </div>
        </div>

        {items.length === 0 ? (
          <div className="empty">
            <div className="empty-copy">
              <h3>Choose your files or try a sample</h3>
              <p>PDFs with selectable text, Word, PowerPoint, Excel, text, Markdown, HTML, CSV, and subtitles.</p>
              <div className="row">
                <label className="button">
                  Browse files
                  <input
                    type="file"
                    multiple
                    hidden
                    onChange={(event) => {
                      if (event.target.files) void upload(event.target.files);
                      event.target.value = "";
                    }}
                  />
                </label>
                <button
                  className="button ghost"
                  disabled={!!busy}
                  onClick={openSample}
                >
                  Open sample guide
                </button>
              </div>
            </div>
            <div className="preview-cards" aria-hidden="true">
              <article className="file-card pdf">PDF</article>
              <article className="file-card ppt">PPT</article>
              <article className="file-card link">Link</article>
            </div>
          </div>
        ) : (
          <ul className="cards">
            {items.map((item) => (
              <li key={item.id} className={`source-card kind-${item.kind}`}>
                <span className="kind">{item.kind}</span>
                <strong>{item.name}</strong>
                <button className="icon-button" onClick={() => void run("Removing", () => api(`/api/shelf/${item.id}`, { method: "DELETE" }))}>
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}

        <form
          className="link-row"
          onSubmit={(event) => {
            event.preventDefault();
            const url = link.trim();
            if (!url) return;
            void run("Fetching link", async () => {
              await api("/api/shelf/link", { method: "POST", body: JSON.stringify({ url }) });
              setLink("");
            });
          }}
        >
          <input
            aria-label="Link to a study source"
            placeholder="Paste a public web or YouTube link"
            value={link}
            onChange={(event) => setLink(event.target.value)}
          />
          <button className="button ghost" disabled={!link.trim() || !!busy}>
            Add
          </button>
        </form>

        <div className="options">
          <label>
            <span>Goal (optional)</span>
            <input
              value={goal}
              maxLength={400}
              placeholder="e.g. Review memory and recall for my psychology exam"
              onChange={(event) => setGoal(event.target.value)}
            />
          </label>
          <label>
            Guide language
            <select
              value={guideLanguage}
              onChange={(event) => setGuideLanguage(event.target.value)}
              aria-describedby="language-note"
            >
              <option value="en">English</option>
              <option value="source">Match materials</option>
            </select>
          </label>
          <div className="depth" role="group" aria-label="Study guide depth">
            <button className={depth === "guided" ? "on" : ""} type="button" onClick={() => setDepth("guided")}>
              Guided
            </button>
            <button className={depth === "overview" ? "on" : ""} type="button" onClick={() => setDepth("overview")}>
              Overview
            </button>
          </div>
        </div>

        <p id="language-note">Source quotes stay in their original language so you can verify them.</p>
        <div className="generate-row">
          <p>{busy || (!items.length ? "Add at least one source to start." :
            configured ? "Ready to generate your study guide." : "A model key is required to generate a new guide.")}</p>
          <button
            className="button"
            disabled={!configured || !items.length || !!busy}
            onClick={() =>
              void run("Starting", async () => {
                const created = await api<{ id: string }>("/api/courses", {
                  method: "POST",
                  body: JSON.stringify({ item_ids: items.map((item) => item.id), goal, depth, guide_language: guideLanguage }),
                });
                navigate(`/course/${created.id}`);
              })
            }
          >
            Generate Study Guide
          </button>
        </div>
      </section>

      <section className="steps">
        <h2>How it works</h2>
        <ol>
          <li>
            <strong>Add materials</strong>
            <span>Collect your notes, slides, and readings in one place.</span>
          </li>
          <li>
            <strong>Generate your guide</strong>
            <span>See the original passage behind each key concept.</span>
          </li>
          <li>
            <strong>Test yourself</strong>
            <span>Try a question, ask for a hint, then check the explanation against the source.</span>
          </li>
        </ol>
      </section>

      {courses.length > 0 && (
        <section className="history">
          <h2>Your study guides</h2>
          <ul>
            {courses.map((course) => (
              <li key={course.id}>
                <button className="history-item" onClick={() => navigate(`/course/${course.id}`)}>
                  <strong>{course.title}</strong>
                  <span>{course.status === "ready" ? (course.stage === "partial" ? "Partial guide" : "Ready to study") : course.status}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <footer className="foot">
        Have lecture recordings?{" "}
        <a href={PRODUCT_URL}>Turn them into a study guide on Lynote</a>.
      </footer>
    </div>
  );
}
