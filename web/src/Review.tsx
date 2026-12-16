import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { GitCompareArrows } from "lucide-react";
import { api, ApiError, type Account } from "./client";
import { Diagram } from "./Diagram";
import { GitHubInput } from "./Integrations";
import type { Graph } from "./Intelligence";
import "./review.css";

type Ref = {
  path: string;
  line: number;
  snapshot: string | null;
  file: string | null;
  quote: string;
};
type Impact = Graph & {
  root: string;
  snapshot: string;
  items: {
    path: string;
    file: string;
    line: number;
    snapshot: string;
    via: string[];
    direct: boolean;
    exact: boolean;
    test: boolean;
  }[];
};
type Change = {
  path: string;
  old_path: string | null;
  kind: string;
  incomplete: boolean;
  suggested: string[];
  graphs: Impact[];
  symbols: {
    name: string;
    to: string | null;
    kind: string;
    before: Ref | null;
    after: Ref | null;
  }[];
};
type Finding = {
  category: string;
  severity: string;
  explanation: string;
  action: string;
  rationale: string;
  evidence: Ref[];
  hypothesis?: { text: string; evidence: number };
};
type Result = {
  base: string;
  head: string | null;
  changes: Change[];
  findings: Finding[];
  ai: string;
};
type Props = {
  path: string;
  user: Account;
  jump: (file: string, line: number) => void;
};
type Snapshots = {
  items: { id: string; branch: string; commit_oid: string }[];
  next_offset: number | null;
};

function Trace({ data, base }: { data: Impact; base: string }) {
  const [focus, select] = useState(data.root);
  const isBase = data.snapshot === base;
  return (
    <section className="ai-branch">
      <strong>{isBase ? "Base" : "Head"} import paths</strong>
      <Diagram data={data} focus={focus} select={select} />
      {data.truncated && (
        <p className="warning">Traversal reached its depth or size bound.</p>
      )}
      {["Direct", "Indirect"].map((kind, index) => (
        <div key={kind}>
          <strong>{kind}</strong>
          {data.items
            .filter((i) => i.direct === (index === 0))
            .map((i) => (
              <p key={i.file}>
                <a
                  target="_blank"
                  rel="noreferrer"
                  href={"#evidence=" + [i.snapshot, i.file, i.line].join(",")}
                >
                  {i.path}
                </a>
                {i.test && " · Recommended test"}
                <small>
                  {i.exact
                    ? "Exact static imports"
                    : "Includes inferred imports"}{" "}
                  · {i.via.join(" ← ")}
                </small>
              </p>
            ))}
        </div>
      ))}
    </section>
  );
}

function Results({ data, jump }: { data: Result; jump: Props["jump"] }) {
  function evidence(r: Ref) {
    const label =
      (r.snapshot === data.base ? "Base" : r.snapshot ? "Head" : "Proposed") +
      " · " +
      r.path +
      ":" +
      r.line;
    if (!r.file || !r.snapshot)
      return (
        <details>
          <summary>{label}</summary>
          <code>{r.quote}</code>
        </details>
      );
    const file = r.file;
    return r.snapshot === data.base ? (
      <button className="accent" onClick={() => jump(file, r.line)}>
        {label}
      </button>
    ) : (
      <a
        target="_blank"
        rel="noreferrer"
        href={"#evidence=" + [r.snapshot, file, r.line].join(",")}
      >
        {label}
      </a>
    );
  }
  if (!data.changes.length)
    return <p>No content differences in the screened manifests.</p>;
  return (
    <>
      <strong>
        {data.changes.length} changed file{data.changes.length === 1 ? "" : "s"}{" "}
        ·{" "}
        {data.changes.some((c) => c.incomplete)
          ? "Partial symbol coverage"
          : `${data.changes.reduce((sum, c) => sum + c.symbols.length, 0)} changed symbols`}{" "}
        · {data.findings.length} finding{data.findings.length === 1 ? "" : "s"}
      </strong>
      <small>
        Static reachability suggests possible effects.{" "}
        {data.head
          ? "Both snapshots are traced."
          : "Only the base graph is available for a pasted patch."}{" "}
        Renames are inferred from unique matches.
      </small>
      {data.changes.map((c) => (
        <details key={c.path} className="review-file">
          <summary>
            {c.kind} · {c.old_path && c.old_path + " → "}
            {c.path}
          </summary>
          {c.incomplete && (
            <p className="warning">
              Incomplete or ambiguous syntax. Symbol comparison withheld.
            </p>
          )}
          {c.symbols.map((s) => (
            <div key={s.name} className="ingest-row">
              <strong>
                {s.kind} · {s.name}
                {s.to && " → " + s.to}
              </strong>
              {s.before && evidence(s.before)}
              {s.after && evidence(s.after)}
            </div>
          ))}
          {c.graphs.map((g) =>
            g.items.length ? (
              <Trace key={g.root} data={g} base={data.base} />
            ) : (
              <p key={g.root}>
                {g.snapshot === data.base ? "Base" : "Head"} · No resolved
                importers.
              </p>
            ),
          )}
          {!c.graphs.length && <p>No indexed graph for this new file.</p>}
          {c.suggested.map((p) => (
            <p key={p}>Possible test by filename · {p}</p>
          ))}
        </details>
      ))}
      {!data.findings.length && (
        <p>No findings from the supported checks. Other risks may remain.</p>
      )}
      {data.ai === "withheld" && (
        <p className="muted">
          Local explanation unavailable or unsupported. Static results retained.
        </p>
      )}
      {["high", "medium", "low"].map((level) => {
        const group = data.findings.filter((f) => f.severity === level);
        return (
          group.length > 0 && (
            <section className="ai-run" key={level}>
              <strong data-level={level}>
                {level.toUpperCase()} · {group.length}
              </strong>
              {group.map((f, i) => (
                <article className="ai-card" data-risk={level} key={i}>
                  <strong>
                    {f.category.replaceAll("_", " ")} · static check
                  </strong>
                  <div>
                    {f.explanation}
                    <small>{f.rationale}</small>
                  </div>
                  {f.evidence.map((r, j) => (
                    <div key={j}>
                      {evidence(r)}
                      {r.snapshot && <code>{r.quote}</code>}
                    </div>
                  ))}
                  <div>{f.action}</div>
                  {f.hypothesis && (
                    <div className="ai-branch">
                      Local AI hypothesis · evidence {f.hypothesis.evidence + 1}
                      <p>{f.hypothesis.text}</p>
                    </div>
                  )}
                </article>
              ))}
            </section>
          )
        );
      })}
    </>
  );
}

export function Review({ user, path, jump }: Props) {
  const [mode, setMode] = useState("patch"),
    [head, setHead] = useState(""),
    [patch, setPatch] = useState(""),
    [ai, setAi] = useState(false),
    [offset, setOffset] = useState(0);
  const [repo, base] = path.split("/snapshots/");
  const snapshots = useQuery({
    queryKey: ["repository", user.id, repo, "review-heads", offset],
    enabled: mode === "compare",
    queryFn: () =>
      api<Snapshots>(repo + "/snapshots?limit=20&offset=" + offset),
  });
  const review = useMutation({
    mutationFn: () =>
      api<Result>(
        path + "/analysis/review",
        "POST",
        mode === "patch" ? { patch, ai } : { head, ai },
        user,
      ),
    gcTime: 0,
  });
  const status = review.error instanceof ApiError ? review.error.status : 0;
  return (
    <section id="review" className="ai-panel review" aria-label="Change review">
      <div className="ingest-row">
        <GitCompareArrows size={19} className="accent" />
        <strong>Change review</strong>
        <small>Read only</small>
      </div>
      <small>
        Use the selected snapshot as the base. Analyze both snapshots before
        comparing.
      </small>
      <fieldset disabled={review.isPending}>
        <GitHubInput
          user={user}
          path={path}
          kind="pull"
          onLoadText={(v) => {
            review.reset();
            setMode("patch");
            setPatch(v);
          }}
        />
        <div className="ingest-row">
          {["patch", "compare"].map((m) => (
            <button
              key={m}
              className="refresh"
              aria-pressed={mode === m}
              onClick={() => {
                review.reset();
                setMode(m);
              }}
            >
              {m === "patch" ? "Paste diff" : "Compare snapshots"}
            </button>
          ))}
        </div>
        {mode === "patch" ? (
          <textarea
            rows={5}
            aria-label="Unified diff"
            spellCheck={false}
            placeholder="Paste a unified diff against this base (up to 48 KiB)"
            value={patch}
            onChange={(e) => {
              review.reset();
              setPatch(e.target.value);
            }}
          />
        ) : snapshots.isPending ? (
          <p>Loading snapshots…</p>
        ) : snapshots.isError ? (
          <p role="alert">{snapshots.error.message}</p>
        ) : (
          <div className="ingest-row">
            <select
              aria-label="Head snapshot"
              value={head}
              onChange={(e) => {
                review.reset();
                setHead(e.target.value);
              }}
            >
              <option value="">Choose a head snapshot</option>
              {snapshots.data.items
                .filter((s) => s.id !== base)
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.branch} · {s.commit_oid.slice(0, 12)}
                  </option>
                ))}
            </select>
            {snapshots.data.items.length === 1 &&
              !offset &&
              !snapshots.data.next_offset && (
                <small>Ingest another revision first.</small>
              )}
            {offset > 0 && (
              <button
                className="refresh"
                onClick={() => {
                  review.reset();
                  setOffset(offset - 20);
                  setHead("");
                }}
              >
                Newer
              </button>
            )}
            {snapshots.data.next_offset !== null && (
              <button
                className="refresh"
                onClick={() => {
                  review.reset();
                  setOffset(offset + 20);
                  setHead("");
                }}
              >
                Older
              </button>
            )}
          </div>
        )}
        <div className="ingest-row">
          <label>
            <input
              type="checkbox"
              checked={ai}
              onChange={(e) => {
                review.reset();
                setAi(e.target.checked);
              }}
            />{" "}
            Explain one finding with local AI
          </label>
          <button
            className="refresh"
            disabled={mode === "patch" ? !patch.trim() : !head}
            onClick={() => review.mutate()}
          >
            {review.isPending ? "Reviewing…" : "Run review"}
          </button>
        </div>
      </fieldset>
      {review.isError && (
        <p role="alert">
          {status === 422
            ? "Check paths, context, size and hunk counts against the selected base. Only screened text is supported."
            : status === 409
              ? "Complete syntax analysis on both revisions first."
              : status === 413
                ? "Change set or result too large. Review fewer or smaller files."
                : review.error.message}
        </p>
      )}
      {review.data && <Results data={review.data} jump={jump} />}
    </section>
  );
}
