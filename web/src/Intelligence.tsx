import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Braces, Network, ArrowUpRight } from "lucide-react";
import { api, type Account } from "./client";
import "./syntax.css";
import { Search } from "./Search";

type Scope = {
  user: Account;
  path: string;
  file: string;
  jump: (file: string, line: number) => void;
};
type Run = { id: string; stats: Record<string, number> };
type Status = {
  analysis: Run | null;
  job: {
    id: string;
    state: string;
    done: number;
    total: number | null;
    finished_at: string | null;
    error: string | null;
  } | null;
};
type Vertex = {
  id: string;
  path: string;
  name: string | null;
  file_id: string;
  component: number | null;
  kind: string;
};
type Declaration = Vertex & {
  qualified: string | null;
  start_line: number;
  end_line: number;
  signature: string;
};
type Edge = {
  source: string;
  target: string | null;
  kind: string;
  resolution: string;
  rule: string;
  evidence: {
    specifier: string | null;
    name: string | null;
    alias: string | null;
    start_line: number;
  };
};
type Diagnostic = {
  path: string;
  file_id: string;
  status: string;
  diagnostics: { code: string; start_line?: number }[];
};
type Graph = { nodes: Vertex[]; edges: Edge[]; truncated: boolean };
type Page<T> = { items: T[]; next_offset: number | null };

function useRead<T>(user: Account, url: string) {
  return useQuery({
    queryKey: ["repository", user.id, url],
    queryFn: () => api<T>(url),
    enabled: !!url,
  });
}

export function Intelligence(props: Scope & { canWrite: boolean }) {
  const { user, path, canWrite } = props;
  const url = path + "/analysis";
  const status = useQuery({
    queryKey: ["repository", user.id, url],
    queryFn: () => api<Status>(url),
    refetchInterval: (q) =>
      q.state.data?.job && !q.state.data.job.finished_at ? 1000 : 15000,
  });
  const job = status.data?.job;
  const active = job && !job.finished_at;
  const run = status.data?.analysis;
  const command = useMutation({
    mutationFn: () =>
      api(
        active
          ? path.split("/snapshots/")[0] + "/index-jobs/" + job.id + "/cancel"
          : url,
        "POST",
        job?.state === "failed" ? { retry: job.id } : {},
        user,
        crypto.randomUUID(),
      ),
    onSuccess: () => status.refetch(),
  });
  if (status.isError) return <p role="alert">{status.error.message}</p>;
  return (
    <section className="syntax job-section" aria-label="Code intelligence">
      <div className="ingest-row">
        <Braces className="accent" size={19} />
        <strong>Code intelligence</strong>
        <span className="muted" role="status">
          {status.isPending
            ? "Checking analysis…"
            : job
              ? job.state +
                " · " +
                job.done +
                " / " +
                (job.total ?? "…") +
                " files"
              : "Not analyzed"}
        </span>
        {canWrite && !status.isPending && (
          <button
            className="refresh"
            disabled={command.isPending}
            onClick={() => command.mutate()}
          >
            {active
              ? "Cancel analysis"
              : job?.state === "failed"
                ? "Retry analysis"
                : run
                  ? "Analyze again"
                  : "Analyze snapshot"}
          </button>
        )}
      </div>
      {active && !!job.total && <progress value={job.done} max={job.total} />}
      {command.isError && <p role="alert">{command.error.message}</p>}
      {job?.error && (
        <p className="warning">
          Analysis stopped · {job.error.replaceAll("_", " ")}
        </p>
      )}
      {run && (
        <>
          {job?.id !== run.id && <p>Showing the last completed analysis.</p>}
          <div className="counts">
            {["symbols", "chunks", "edges", "cycles", "unresolved"].map((k) => (
              <div key={k}>
                <strong>{run.stats[k] ?? 0}</strong>
                {k}
              </div>
            ))}
          </div>
          <div className="change-counts">
            {[
              "parsed",
              "reused",
              "invalidated",
              "recomputed",
              "unsupported",
              "partial",
              "limited",
            ].map((k) => (
              <span key={k}>
                {run.stats[k] ?? 0} {k}
              </span>
            ))}
          </div>
          <Workspace key={run.id} {...props} path={url} run={run.id} />
          <Search
            key={"search" + run.id}
            {...props}
            run={run.id}
            canWrite={canWrite && !active}
          />
        </>
      )}
    </section>
  );
}

type Context = Scope & { run: string };
function Workspace(props: Context) {
  const [tab, show] = useState("Symbols");
  const [focus, setFocus] = useState("");
  const [query, search] = useState("");
  const [kind, filter] = useState("");
  const [resolution, setResolution] = useState("");
  const { path, run, user, file, jump } = props;
  const view = (node: string) => {
    setFocus(node);
    show("Graph");
  };
  const outline = tab === "File outline";
  const params = new URLSearchParams({ run_id: run, q: query, kind });
  if (outline) params.set("file_id", file);
  return (
    <>
      <div className="ingest-row">
        {["Symbols", "File outline", "Imports", "Graph", "Diagnostics"].map(
          (name) => (
            <button
              key={name}
              className="refresh"
              aria-pressed={tab === name}
              onClick={() => show(name)}
            >
              {name}
            </button>
          ),
        )}
      </div>
      {(tab === "Symbols" || outline) && (
        <>
          {outline && !file ? (
            <p>Choose a source file below to see its declarations.</p>
          ) : (
            <>
              <div className="fields ingest-row">
                <input
                  aria-label="Search symbols"
                  maxLength={128}
                  placeholder="Find a qualified name"
                  value={query}
                  onChange={(e) => search(e.target.value)}
                />
                <select
                  aria-label="Symbol kind"
                  value={kind}
                  onChange={(e) => filter(e.target.value)}
                >
                  <option value="">All kinds</option>
                  {[
                    "function",
                    "class",
                    "method",
                    "constructor",
                    "interface",
                    "type",
                    "constant",
                    "variable",
                    "enum",
                    "field",
                    "overload",
                  ].map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
              </div>
              <Rows<Declaration>
                key={String(params)}
                user={user}
                url={path + "/symbols?" + params}
                render={(s) => (
                  <>
                    <button
                      onClick={() => jump(s.file_id, s.start_line)}
                      title={s.signature}
                    >
                      <b>{s.qualified ?? "(anonymous)"}</b> · {s.kind}
                      <small>
                        {s.path} · L{s.start_line}–{s.end_line}{" "}
                        <ArrowUpRight size={13} />
                      </small>
                    </button>
                    <button
                      aria-label={
                        "Explore " +
                        (s.qualified ?? "anonymous") +
                        " dependencies"
                      }
                      onClick={() => view(s.id)}
                    >
                      <Network size={16} />
                    </button>
                  </>
                )}
              />
            </>
          )}
        </>
      )}
      {tab === "Imports" && (
        <>
          <div className="ingest-row">
            <select
              aria-label="Resolution"
              value={resolution}
              onChange={(e) => setResolution(e.target.value)}
            >
              <option value="">All resolutions</option>
              {[
                "exact",
                "heuristic",
                "unresolved",
                "external",
                "ambiguous",
                "dynamic",
              ].map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </div>
          <Rows<Edge & Vertex>
            user={user}
            key={resolution}
            url={
              path +
              "/imports?run_id=" +
              run +
              (resolution ? "&resolution=" + resolution : "")
            }
            render={(e) => (
              <>
                <button onClick={() => jump(e.file_id, e.evidence.start_line)}>
                  {e.path} · L{e.evidence.start_line}
                  <small>
                    {e.kind} {e.evidence.name}{" "}
                    {e.evidence.alias && "as " + e.evidence.alias}{" "}
                    {e.evidence.specifier ?? "(expression)"}
                  </small>
                </button>
                <button onClick={() => view(e.source)}>
                  <span
                    className={
                      e.resolution === "unresolved" ? "warning" : "accent"
                    }
                  >
                    {e.resolution}
                  </span>
                  <small>{e.rule}</small>
                </button>
              </>
            )}
          />
        </>
      )}
      {tab === "Diagnostics" && (
        <Rows<Diagnostic>
          user={user}
          url={path + "/diagnostics?run_id=" + run}
          render={(d) => (
            <div>
              {d.path} · {d.status}
              {d.diagnostics.map((e, i) => (
                <button
                  key={i}
                  onClick={() => jump(d.file_id, e.start_line ?? 1)}
                >
                  <small>
                    {e.code.replaceAll("_", " ")}{" "}
                    {e.start_line && "· L" + e.start_line}
                  </small>
                </button>
              ))}
            </div>
          )}
        />
      )}
      {tab === "Graph" && (
        <Dependencies {...props} focus={focus} select={setFocus} />
      )}
    </>
  );
}

function Rows<T>({
  user,
  url,
  render,
}: {
  user: Account;
  url: string;
  render: (row: T) => React.ReactNode;
}) {
  const [pages, setPages] = useState([0]);
  const result = useRead<Page<T>>(
    user,
    url + "&limit=12&offset=" + pages.at(-1),
  );
  if (result.isError) return <p role="alert">{result.error.message}</p>;
  if (result.isPending) return <p>Reading analysis…</p>;
  const { items, next_offset } = result.data;
  return (
    <>
      {items.length ? (
        <ul className="syntax-list">
          {items.map((row, i) => (
            <li key={i}>{render(row)}</li>
          ))}
        </ul>
      ) : (
        <p>No matching records.</p>
      )}
      {(pages.length > 1 || next_offset !== null) && (
        <div className="ingest-actions">
          <button
            disabled={pages.length === 1}
            onClick={() => setPages(pages.slice(0, -1))}
          >
            Previous
          </button>
          <button
            disabled={next_offset === null}
            onClick={() =>
              next_offset !== null && setPages([...pages, next_offset])
            }
          >
            Next
          </button>
        </div>
      )}
    </>
  );
}

function Dependencies({
  user,
  path,
  run,
  focus,
  select,
  file,
  jump,
}: Context & { focus: string; select: (id: string) => void }) {
  const [direction, setDirection] = useState("outgoing");
  const [depth, setDepth] = useState("1");
  const [kind, setKind] = useState("all");
  const [page, setPage] = useState(0);
  const list = useRead<Page<Vertex>>(
    user,
    path + "/nodes?files=true&run_id=" + run + "&limit=25&offset=" + page,
  );
  const current = useRead<Page<Vertex>>(
    user,
    file ? path + "/nodes?files=true&run_id=" + run + "&file_id=" + file : "",
  );
  const node = focus || current.data?.items[0]?.id || list.data?.items[0]?.id;
  const graph = useRead<Graph>(
    user,
    node
      ? path +
          "/graph?" +
          new URLSearchParams({
            node,
            depth,
            direction,
            kind,
            run_id: run,
            limit: "14",
          })
      : "",
  );
  const data = graph.data;
  const label = (id: string) => {
    const n = data?.nodes.find((n) => n.id === id);
    return n ? n.path + (n.name ? " · " + n.name : "") : "";
  };
  if (list.isError) return <p role="alert">{list.error.message}</p>;
  if (list.isPending) return <p>Loading files…</p>;
  if (!node) return <p>No files to explore.</p>;
  return (
    <>
      <div className="ingest-row">
        {page > 0 && (
          <button onClick={() => setPage(page - 25)}>Previous files</button>
        )}
        <select
          aria-label="Graph file"
          value={list.data.items.some((f) => f.id === node) ? node : ""}
          onChange={(e) => select(e.target.value)}
        >
          <option disabled value="">
            Select file
          </option>
          {list.data.items.map((f) => (
            <option key={f.id} value={f.id}>
              {f.path}
              {f.component ? " ↻" : ""}
            </option>
          ))}
        </select>
        {list.data.next_offset !== null && (
          <button onClick={() => setPage(page + 25)}>Next files</button>
        )}
        <select
          aria-label="Relationship"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
        >
          {[
            "all",
            "imports",
            "contains",
            "exports",
            "inherits",
            "implements",
            "call",
            "require",
            "reexport",
            "type_import",
          ].map((k) => (
            <option key={k} value={k}>
              {k === "all" ? "All relationships" : k}
            </option>
          ))}
        </select>
        <select
          aria-label="Graph depth"
          value={depth}
          onChange={(e) => setDepth(e.target.value)}
        >
          {[1, 2, 3, 4, 5].map((i) => (
            <option key={i} value={i}>
              Depth {i}
            </option>
          ))}
        </select>
      </div>
      <div className="ingest-row">
        {["outgoing", "incoming"].map((d) => (
          <button
            key={d}
            className="refresh"
            aria-pressed={direction === d}
            onClick={() => setDirection(d)}
          >
            {d === "outgoing" ? "Outgoing" : "Incoming"}
          </button>
        ))}
        <strong>{label(node)}</strong>
      </div>
      {graph.isError ? (
        <p role="alert">{graph.error.message}</p>
      ) : !data ? (
        <p>Tracing dependencies…</p>
      ) : (
        <>
          <Diagram data={data} focus={node} select={select} />
          {data.truncated && (
            <p className="warning">
              Showing a limited graph. Narrow the relationship or depth.
            </p>
          )}
          {!data.edges.length && (
            <p>No {direction} relationships for this filter.</p>
          )}
          <ul aria-label={direction + " relationships"} className="syntax-list">
            {data.edges.map((e, i) => (
              <li key={i}>
                <button
                  onClick={() => {
                    const source = data.nodes.find((n) => n.id === e.source);
                    if (source) jump(source.file_id, e.evidence.start_line);
                  }}
                >
                  {label(e.source)} · L{e.evidence.start_line}
                  <small>
                    {e.kind} · {e.resolution} · {e.rule}
                  </small>
                </button>
                {e.target ? (
                  <button onClick={() => select(e.target!)}>
                    → {label(e.target)}
                  </button>
                ) : (
                  <span className="warning">
                    {e.evidence.specifier ?? e.evidence.name ?? "expression"}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

function Diagram({
  data,
  focus,
  select,
}: {
  data: Graph;
  focus: string;
  select: (id: string) => void;
}) {
  // Lay out by undirected distance so no connector crosses an intermediate column.
  const layers: string[][] = [[focus]];
  const visited = new Set([focus]);
  for (const layer of layers) {
    const next: string[] = [];
    for (const { source, target } of data.edges) {
      if (!target) continue;
      const other = layer.includes(source)
        ? target
        : layer.includes(target)
          ? source
          : null;
      if (other && !visited.has(other)) {
        visited.add(other);
        next.push(other);
      }
    }
    if (next.length) layers.push(next);
  }
  const height = 24 + Math.max(...layers.map((l) => l.length)) * 84;
  const positions = layers.flatMap((layer, level) =>
    layer.map((id, row) => ({
      ...data.nodes.find((n) => n.id === id)!,
      x: 120 + level * 270,
      y: height / 2 + (row - (layer.length - 1) / 2) * 84,
    })),
  );
  return (
    <div className="graph-scroll" role="group" aria-label="Dependency graph">
      <div className="diagram" style={{ height, width: layers.length * 270 }}>
        <svg width="100%" height={height} aria-hidden="true">
          <defs>
            <marker
              id="tip"
              markerWidth="8"
              markerHeight="8"
              refX="7"
              refY="4"
              orient="auto"
            >
              <path d="M0 0L8 4L0 8Z" fill="#9aaea0" />
            </marker>
          </defs>
          {data.edges.map((e, i) => {
            const a = positions.find((p) => p.id === e.source),
              b = positions.find((p) => p.id === e.target);
            if (!a || !b) return null;
            const sign = a.x < b.x ? 1 : -1;
            const lane = sign * (e.resolution === "heuristic" ? 12 : 5);
            const d =
              a === b
                ? `M${a.x - 65} ${a.y - 23} q65 -36 130 0`
                : a.x === b.x
                  ? `M${a.x + 90} ${a.y} q62 ${(b.y - a.y) / 2} 0 ${b.y - a.y}`
                  : `M${a.x + sign * 90} ${a.y + lane} C${a.x + sign * 137} ${a.y + lane + sign * 6} ${b.x - sign * 137} ${b.y + lane + sign * 6} ${b.x - sign * 90} ${b.y + lane}`;
            return (
              <path
                key={i}
                d={d}
                fill="none"
                stroke="#9aaea0"
                strokeWidth="1.5"
                strokeDasharray={
                  e.resolution === "heuristic" ? "4 4" : undefined
                }
                markerEnd="url(#tip)"
              />
            );
          })}
        </svg>
        {positions.map((n) => (
          <button
            key={n.id}
            style={{ left: n.x - 90, top: n.y - 23 }}
            aria-pressed={n.id === focus}
            title={n.path}
            onClick={() => select(n.id)}
          >
            {n.name ?? n.path}
            <small>
              {n.kind}
              {n.component ? " · ↻ Cycle " + n.component : ""}
            </small>
          </button>
        ))}
      </div>
    </div>
  );
}
