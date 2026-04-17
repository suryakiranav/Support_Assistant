import { useMemo, useState } from "react";

const SAMPLE_COMPLAINTS = [
  "My product arrived late and damaged. Can I get a refund?",
  "I was charged twice for the same order.",
  "My coupon is not working during checkout.",
  "I received the wrong item in my package."
];

function toApiUrl(path) {
  const base = import.meta.env.VITE_API_BASE_URL?.trim();
  if (!base) return path;
  return `${base.replace(/\/$/, "")}${path}`;
}

function RetrievedDocs({ docs }) {
  if (!docs?.length) return null;

  return (
    <section className="docs-panel">
      <h3>Retrieved Policies</h3>
      <div className="docs-grid">
        {docs.map((doc, index) => (
          <article key={`${doc.title}-${index}`} className="doc-card">
            <header>
              <p>{doc.title}</p>
              <span>{Number(doc.score).toFixed(3)}</span>
            </header>
            <p>{doc.content}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

export default function App() {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState("strict");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  const modeHint = useMemo(() => {
    if (mode === "strict") return "Strict mode: deterministic, policy-first response.";
    return "Friendly mode: empathetic tone, still policy-bound.";
  }, [mode]);

  async function generateResponse(inputQuery) {
    const text = (inputQuery ?? query).trim();
    if (!text || loading) return;

    setLoading(true);
    setError("");

    try {
      const response = await fetch(toApiUrl("/api/generate"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: text, mode })
      });

      const payload = await response.json();
      if (!response.ok) {
        throw new Error(payload.error || "Unable to generate response");
      }

      setResult({
        input: text,
        ...payload
      });
      setQuery("");
    } catch (err) {
      setError(err.message || "Something went wrong");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="app-shell">
      <div className="mesh" aria-hidden="true" />
      <main className="layout">
        <section className="input-panel">
          <p className="eyebrow">AI-Assisted Customer Support</p>
          <h1>Policy-grounded reply generator</h1>
          <p className="lead">
            Enter a complaint, choose a response mode, and generate a policy-based customer support draft using BM25 retrieval and OpenRouter.
          </p>

          <label htmlFor="mode">Response mode</label>
          <select id="mode" value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="strict">Strict Policy</option>
            <option value="friendly">Friendly Tone</option>
          </select>
          <p className="hint">{modeHint}</p>

          <label htmlFor="complaint">Customer complaint</label>
          <textarea
            id="complaint"
            rows={8}
            placeholder="Example: My order shows delivered but I have not received the package."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />

          <div className="button-row">
            <button onClick={() => generateResponse()} disabled={loading || !query.trim()}>
              {loading ? "Generating..." : "Generate Response"}
            </button>
          </div>

          <div className="samples">
            <p>Quick examples</p>
            {SAMPLE_COMPLAINTS.map((sample) => (
              <button key={sample} onClick={() => generateResponse(sample)} disabled={loading}>
                {sample}
              </button>
            ))}
          </div>
        </section>

        <section className="output-panel">
          <h2>Output</h2>

          {error && <p className="error-box">{error}</p>}

          {!result && !error && (
            <p className="empty-state">
              No response yet. Submit a complaint to view the generated answer, retrieval source docs, and parameters.
            </p>
          )}

          {result && (
            <>
              <article className="result-card">
                <div className="meta-row">
                  <span className={`tag tag-${result.mode}`}>{result.mode}</span>
                  <span>BM25 top score: {result.parameters?.bm25_top_score?.toFixed(3)}</span>
                </div>
                <p className="input-copy">Complaint: {result.input}</p>
                <p className="response-copy">{result.response}</p>
                <div className="chips">
                  <span>temperature {result.parameters?.temperature}</span>
                  <span>max_tokens {result.parameters?.max_tokens}</span>
                  {result.parameters?.reasoning_tokens != null && (
                    <span>reasoning_tokens {result.parameters.reasoning_tokens}</span>
                  )}
                </div>
              </article>

              <RetrievedDocs docs={result.retrieved_docs} />
            </>
          )}
        </section>
      </main>
    </div>
  );
}
