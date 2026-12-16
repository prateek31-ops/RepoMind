import { useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { Search as Magnifier, ChartColumn, ArrowUpRight } from "lucide-react";
import { api, type Account } from "./client";
import "./search.css";
import { Assistant } from "./Assistant";

type Props = {
  user: Account;
  path: string;
  run: string;
  canWrite: boolean;
  jump: (id: string, line: number) => void;
};
type Index = {
  id: string;
  analysis_id: string;
  commit_oid: string;
  stats: {
    generated: number;
    reused: number;
    invalidated: number;
    documents: number;
    semantic: boolean;
    split_inputs: number;
  };
};
type State = {
  index: Index | null;
  job: {
    id: string;
    state: string;
    error: string | null;
    done: number;
    total: number | null;
    finished_at: string | null;
    search_kind: string;
    search_analysis_id: string;
  } | null;
};
type Model = { available: boolean; model: string; dimensions: number };
type Hit = {
  rank: number;
  position: number;
  chunk_id: string;
  file_id: string;
  path: string;
  start_line: number;
  end_line: number;
  symbol: string | null;
  language: string;
  excerpt: string;
  score: number;
  keyword_rank: number | null;
  vector_rank: number | null;
  cosine: number | null;
  bm25: number | null;
  graph: {
    direction: string;
    kind: string;
    resolution: string;
    seed_path: string;
    seed_line: number;
  } | null;
};
type Result = {
  items: Hit[];
  requested: string;
  mode: string;
  fallback_reason: string | null;
  timings_ms: Record<string, number>;
  context_limited: boolean;
};
const modes: Record<string, string> = {
  keyword: "BM25",
  vector: "Vector",
  hybrid: "Hybrid · RRF",
  dependency_hybrid: "Hybrid + dependencies",
};
const names = Object.keys(modes);
function useResource<T>(user: Account, url: string) {
  return useQuery({
    queryKey: ["repository", user.id, url],
    queryFn: () => api<T>(url),
    refetchInterval: 30000,
  });
}
export function Search(props: Props) {
  const { user, path, run, canWrite } = props;
  const repo = path.split("/snapshots/")[0]!;
  const endpoint = path + "/search-index";
  const model = useResource<Model>(user, repo + "/search-model");
  const [dashboard, show] = useState(false);
  const status = useQuery({
    queryKey: ["repository", user.id, endpoint],
    queryFn: () => api<State>(endpoint),
    refetchInterval: (q) =>
      q.state.data?.job && !q.state.data.job.finished_at ? 900 : 15000,
  });
  const job = status.data?.job;
  const index = status.data?.index;
  const active = job && !job.finished_at;
  const available = model.data?.available === true;
  const command = useMutation({
    mutationFn: (kind: string) =>
      api(
        active ? repo + "/index-jobs/" + job.id + "/cancel" : endpoint,
        "POST",
        active
          ? {}
          : kind === "retry" && job
            ? {
                analysis_id: job.search_analysis_id,
                kind: job.search_kind,
                retry: job.id,
              }
            : { analysis_id: run, kind },
        user,
        crypto.randomUUID(),
      ),
    onSuccess: () => status.refetch(),
  });
  if (status.isError) return <p role="alert">{status.error.message}</p>;
  return (
    <section id="code-search" className="code-search" aria-label="Code search">
      <div className="ingest-row">
        <Magnifier size={18} className="accent" />
        <strong>Code search</strong>
        <button
          className="refresh"
          aria-expanded={dashboard}
          onClick={() => show(!dashboard)}
        >
          <ChartColumn size={15} /> Evaluation
        </button>
      </div>
      {dashboard && <Dashboard user={user} repo={repo} />}
      <div className="ingest-row">
        <span className={available ? "accent" : "muted"}>
          {model.isPending
            ? "Checking encoder…"
            : available
              ? "Local MiniLM · 384 dimensions"
              : "Encoder offline · BM25 available"}
        </span>
        {canWrite &&
          !status.isPending &&
          (active ? (
            <button
              className="refresh"
              disabled={command.isPending}
              onClick={() => command.mutate("cancel")}
            >
              Cancel indexing
            </button>
          ) : (
            <>
              {job?.state === "failed" && (
                <button
                  className="refresh"
                  disabled={command.isPending}
                  onClick={() => command.mutate("retry")}
                >
                  Retry indexing
                </button>
              )}
              {available && (
                <button
                  className="refresh"
                  disabled={command.isPending}
                  onClick={() => command.mutate("enriched")}
                >
                  Build hybrid index
                </button>
              )}
              {(!index?.stats.semantic || !available) && (
                <button
                  className="refresh"
                  disabled={command.isPending}
                  onClick={() => command.mutate("lexical")}
                >
                  Build lexical index
                </button>
              )}
            </>
          ))}
      </div>
      {command.isError && <p role="alert">{command.error.message}</p>}
      {active && (
        <>
          <span role="status">
            {job.state} · {job.done} / {job.total ?? "…"} chunks
          </span>
          {!!job.total && <progress value={job.done} max={job.total} />}
        </>
      )}
      {job?.error && (
        <p className="warning">
          Indexing · {job.error.replaceAll("_", " ")}.{" "}
          {index
            ? "The last published index is still available."
            : "Try a lexical index."}
        </p>
      )}
      {index ? (
        <>
          <div className="change-counts">
            <span>{index.stats.documents} indexed chunks</span>
            {index.stats.semantic && (
              <>
                <span>{index.stats.generated} vectors generated</span>
                <span>{index.stats.reused} vectors reused</span>
                <span>{index.stats.invalidated} invalidated</span>
                <span>{index.stats.split_inputs} multi-window inputs</span>
              </>
            )}
          </div>
          {index.analysis_id !== run && (
            <p className="warning">
              This index uses an earlier analysis of this commit.
            </p>
          )}
          <Find
            key={index.id}
            {...props}
            repo={repo}
            index={index}
            online={available}
          />
          {canWrite && (
            <Assistant
              key={"ai" + index.id}
              user={user}
              path={path}
              semantic={index.stats.semantic}
              jump={props.jump}
            />
          )}
        </>
      ) : (
        !active && (
          <p className="muted">
            {status.isPending
              ? "Checking index…"
              : "No search index for this snapshot."}
          </p>
        )
      )}
    </section>
  );
}

function Find({
  user,
  path,
  repo,
  index,
  online,
  jump,
}: Props & { repo: string; index: Index; online: boolean }) {
  const [query, edit] = useState("");
  const [prefix, setPrefix] = useState("");
  const [lang, language] = useState("");
  const [kind, setKind] = useState("");
  const [mode, choose] = useState(
    online && index.stats.semantic ? "hybrid" : "keyword",
  );
  const [tests, includeTests] = useState(true);
  const [fallback, allowFallback] = useState(false);
  const snapshot = path.split("/").at(-1)!;
  const search = useMutation({
    gcTime: 0,
    mutationFn: () =>
      api<Result>(
        repo + "/search",
        "POST",
        {
          query,
          snapshot_id: snapshot,
          index_id: index.id,
          mode,
          include_tests: tests,
          fallback: mode !== "keyword" && fallback,
          languages: lang ? [lang] : [],
          kinds: kind ? [kind] : [],
          path: prefix,
        },
        user,
      ),
  });
  const result = search.data;
  return (
    <>
      <form
        className="fields search-form"
        onSubmit={(e) => {
          e.preventDefault();
          search.mutate();
        }}
      >
        <div className="ingest-row">
          <input
            type="search"
            placeholder="Describe behavior or enter an identifier"
            maxLength={2000}
            aria-label="Search code"
            value={query}
            onChange={(e) => edit(e.target.value)}
          />
          <button
            className="primary"
            disabled={!query.trim() || search.isPending}
          >
            <Magnifier size={15} /> Search
          </button>
        </div>
        <div className="ingest-row">
          <select
            aria-label="Search mode"
            value={mode}
            onChange={(e) => choose(e.target.value)}
          >
            {names.map((m) => (
              <option
                key={m}
                value={m}
                disabled={!index.stats.semantic && m !== "keyword"}
              >
                {modes[m]}
              </option>
            ))}
          </select>
          <select
            aria-label="Search language"
            value={lang}
            onChange={(e) => language(e.target.value)}
          >
            <option value="">All languages</option>
            {["python", "javascript", "jsx", "typescript", "tsx", "text"].map(
              (l) => (
                <option key={l}>{l}</option>
              ),
            )}
          </select>
          <select
            aria-label="Search kind"
            value={kind}
            onChange={(e) => setKind(e.target.value)}
          >
            <option value="">All declarations</option>
            {[
              "function",
              "method",
              "class",
              "constructor",
              "interface",
              "type",
              "constant",
              "variable",
              "field",
              "enum",
              "overload",
            ].map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
          <input
            aria-label="Path prefix"
            placeholder="Path prefix"
            value={prefix}
            maxLength={1024}
            onChange={(e) => setPrefix(e.target.value)}
          />
        </div>
        <div className="ingest-row search-options">
          <label>
            <input
              type="checkbox"
              checked={tests}
              onChange={(e) => includeTests(e.target.checked)}
            />
            Include test files
          </label>
          {mode !== "keyword" && (
            <label>
              <input
                type="checkbox"
                checked={fallback}
                onChange={(e) => allowFallback(e.target.checked)}
              />
              Allow BM25 fallback
            </label>
          )}
        </div>
        {!online && mode !== "keyword" && !fallback && (
          <p className="warning">
            This mode needs the encoder. Select BM25 or allow fallback.
          </p>
        )}
      </form>
      {search.isPending && <p role="status">Searching this commit…</p>}
      {search.isError && (
        <p role="alert">
          Search unavailable. Check the active index, model and filters.{" "}
          {search.error.message}
        </p>
      )}
      {result && (
        <>
          {result.fallback_reason && (
            <p role="status" className="warning">
              {modes[result.requested]} unavailable ·{" "}
              {result.fallback_reason.replaceAll("_", " ")}. Showing BM25
              results.
            </p>
          )}
          <div className="change-counts">
            <strong>
              {modes[result.mode]} · {result.items.length} results
            </strong>
            <span>{result.timings_ms.total?.toFixed(1)} ms</span>
            <code>{index.commit_oid.slice(0, 12)}</code>
          </div>
          {result.context_limited && (
            <p>Excerpt budget reached. Narrow your filters.</p>
          )}
          {!result.items.length && !result.context_limited && (
            <p>No matching evidence in this snapshot.</p>
          )}
          <ol className="hits">
            {result.items.map((h) => (
              <li key={h.chunk_id}>
                <div className="ingest-row">
                  <button onClick={() => jump(h.file_id, h.start_line)}>
                    #{h.rank} {h.path} · L{h.start_line}–{h.end_line}{" "}
                    <ArrowUpRight size={13} />
                  </button>
                  <a
                    href={
                      "#evidence=" +
                      [snapshot, h.file_id, h.start_line].join(",")
                    }
                    onClick={() => jump(h.file_id, h.start_line)}
                  >
                    Source link
                  </a>
                </div>
                <div className="change-counts">
                  <b>{h.symbol ?? h.language}</b>
                  {h.keyword_rank && (
                    <span>
                      BM25 #{h.keyword_rank} · {h.bm25?.toFixed(3)}
                    </span>
                  )}
                  {h.vector_rank && (
                    <span>
                      Cosine #{h.vector_rank} · {h.cosine?.toFixed(3)}
                    </span>
                  )}
                  {result.mode.includes("hybrid") && (
                    <span>RRF {h.score.toFixed(5)}</span>
                  )}
                  {h.graph && (
                    <span className="accent">
                      {h.graph.direction} {h.graph.kind} · {h.graph.resolution}{" "}
                      · from {h.graph.seed_path} L{h.graph.seed_line}
                    </span>
                  )}
                </div>
                <pre tabIndex={0}>
                  <code>
                    {h.excerpt
                      .split(
                        /(\b(?:def|class|import|from|export|async|await|return|if|else|const|function|interface|raise|try|catch)\b)/g,
                      )
                      .map((s, i) => (i % 2 ? <span key={i}>{s}</span> : s))}
                  </code>
                </pre>
              </li>
            ))}
          </ol>
        </>
      )}
    </>
  );
}

type Metrics = {
  recall1: number;
  recall5: number;
  recall10: number;
  mrr: number;
  p50: number;
  p95: number;
  answerable: number;
  unanswerable: number;
  no_result: number;
};
type Question = {
  id: string;
  source: string;
  category: string;
  query: string;
  labels: [string, number, number][];
  results: Record<
    string,
    {
      metrics: { recall10?: number; no_result?: number };
      ms: number;
      top: [string, number, number][];
    }
  >;
};
type Report = {
  version: string;
  digest: string;
  summary: Record<string, Metrics>;
  config: { candidates: number; rrf: number };
  queries: Question[];
  indexing: {
    dataset: string;
    trial: number;
    throughput: number;
    generated: number;
    reused: number;
  }[];
};
function Dashboard({ user, repo }: { user: Account; repo: string }) {
  const report = useResource<Report>(user, repo + "/evaluations");
  const [selected, select] = useState("");
  const [failed, fail] = useState(false);
  if (report.isError)
    return <p role="alert">Reference evaluation unavailable.</p>;
  if (report.isPending) return <p>Reading the saved evaluation…</p>;
  const data = report.data;
  const list = data.queries.filter(
    (q) =>
      !failed ||
      Object.values(q.results).some(
        (r) => r.metrics.recall10 === 0 || r.metrics.no_result === 0,
      ),
  );
  const q = list.find((i) => i.id === selected) ?? list[0];
  return (
    <section aria-label="Reference evaluation" className="evaluation">
      <strong>Held-out reference corpus · {data.version}</strong>
      <p>
        {data.queries.length} queries · {data.config.candidates} candidates ·
        RRF k={data.config.rrf} · MiniLM CPU
      </p>
      <p className="muted">
        Saved reference fixtures and public source. These measurements do not
        describe your repository.
      </p>
      <div
        className="metrics"
        role="region"
        aria-label="Retrieval comparison"
        tabIndex={0}
      >
        <table>
          <thead>
            <tr>
              {[
                "Mode",
                "R@1",
                "R@5",
                "R@10",
                "MRR",
                "p50 ms",
                "p95 ms",
                "Empty / absent",
              ].map((s) => (
                <th key={s}>{s}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.entries(data.summary).map(([m, r]) => (
              <tr key={m}>
                <th>{modes[m]}</th>
                {[r.recall1, r.recall5, r.recall10, r.mrr, r.p50, r.p95].map(
                  (v, i) => (
                    <td key={i}>{v.toFixed(i < 4 ? 3 : 1)}</td>
                  ),
                )}
                <td>
                  {r.no_result} / {r.unanswerable}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <details>
        <summary>Embedding throughput and reuse</summary>
        {data.indexing.map((t) => (
          <p key={t.dataset + t.trial}>
            {t.dataset} · Trial {t.trial} · {t.throughput.toFixed(1)} inputs/s
            full · {t.reused} reused, {t.generated} generated on update
          </p>
        ))}
      </details>
      <div className="ingest-row">
        <select
          aria-label="Evaluation query"
          value={q?.id}
          onChange={(e) => select(e.target.value)}
        >
          {list.map((item) => (
            <option value={item.id} key={item.id}>
              {item.query}
            </option>
          ))}
        </select>
        <button
          className="refresh"
          aria-pressed={failed}
          onClick={() => fail(!failed)}
        >
          Show failures
        </button>
      </div>
      {q && (
        <>
          <strong>
            {q.source} · {q.category}
          </strong>
          <p>{q.query}</p>
          <p>
            Expected ·{" "}
            {q.labels.map(([f, n]) => f + " L" + n).join(", ") ||
              "No relevant evidence"}
          </p>
          {Object.entries(q.results).map(([m, r]) => (
            <div key={m}>
              <b>{modes[m]}</b> · {r.ms.toFixed(1)} ms ·{" "}
              {r.metrics.recall10 == null
                ? r.metrics.no_result
                  ? "Correctly empty"
                  : "Returned candidates"
                : "Recall@10 " + r.metrics.recall10.toFixed(2)}
              <small>
                {r.top.map(([f, n]) => f + " L" + n).join(" · ") || "No hits"}
              </small>
            </div>
          ))}
        </>
      )}
    </section>
  );
}
