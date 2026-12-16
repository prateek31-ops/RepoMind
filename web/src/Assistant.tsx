import { useState, useEffect } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { api, client, switchSession, type Account } from "./client";
import "./assistant.css";
import { GitHubInput, McpGrant } from "./Integrations";

type Props = {
  user: Account;
  path: string;
  semantic: boolean;
  jump: (file: string, line: number) => void;
};
type EventRow = {
  stage: string;
  name: string;
  mode?: string;
  outcome: string;
  ms?: number;
  count?: number;
  output_tokens?: number;
};
type Progress = { state: string; events: EventRow[] };
type Ref = {
  id: string;
  file_id: string;
  path: string;
  symbol: string | null;
  start_line: number;
  end_line: number;
};
type Run = Progress & {
  id: string;
  done: boolean;
  question: string;
  objective: string;
  commit: string;
  snapshot_id: string;
  error: string | null;
  elapsed_ms: number;
  evidence: Ref[];
  graph: {
    kind: string;
    resolution: string;
    line: number;
    source_path: string | null;
    target_path: string | null;
  }[];
  result: {
    status: string;
    reason: string;
    answer: {
      summary?: string;
      evidence?: string;
      origin?: string;
      citations?: string[];
      observations?: { evidence: string; text: string }[];
      fix?: string;
      test?: string;
    };
    context: string[];
    candidates: string[];
    missing?: string[];
    branches?: {
      assessment?: string;
      evidence: string;
      guard_line: number;
      exception_line: number;
      related: string[];
      error_match: boolean | null;
    }[];
    uncertainty: string;
  } | null;
};
type Summary = {
  n: number;
  answers: number;
  answerable: number;
  correct: number | null;
  coverage: number;
  valid: number;
  abstention_recall: number | null;
  calls_per_run: number;
};
type Item = { id: string; question: string; objective: string; state: string };

function useRead<T>(user: Account, url: string) {
  return useQuery({
    queryKey: ["repository", user.id, url],
    queryFn: () => api<T>(url),
    enabled: !!url,
  });
}

function Comparison({ user, root }: { user: Account; root: string }) {
  const saved = useRead<{ summary: Record<string, Summary> }>(
    user,
    root + "/evaluation",
  );
  if (saved.isError)
    return <p role="alert">Reference measurements unavailable.</p>;
  if (!saved.data) return <p>Reading measurements…</p>;
  return (
    <div className="ai-card">
      <strong>Parcel desk · held-out fixture · evidence-v1</strong>
      <p>
        Automated criteria and evidence checks. These scores don’t measure your
        repository.
      </p>
      {Object.entries(saved.data.summary).map(([key, r]) => (
        <p key={key}>
          <b>{key}</b> · {r.n} cases · {Math.round(r.coverage * 100)}% evidence
          coverage · {r.calls_per_run} calls per run
          {r.correct !== null && (
            <>
              {" "}
              · {r.correct}/{r.answerable} criteria passes · {r.valid}/
              {r.answers} citations resolved
            </>
          )}
        </p>
      ))}
    </div>
  );
}

function Evidence({
  user,
  snapshot,
  endpoint,
  refRow,
  jump,
  expanded = false,
}: {
  user: Account;
  endpoint: string;
  refRow: Ref;
  jump: Props["jump"];
  expanded?: boolean;
  snapshot: string;
}) {
  const [open, set] = useState(expanded);
  const data = useRead<{ text: string }>(
    user,
    open ? endpoint + "/evidence/" + refRow.id : "",
  );
  return (
    <div className="ai-reference">
      <a
        className="accent"
        href={
          "#evidence=" + [snapshot, refRow.file_id, refRow.start_line].join(",")
        }
        onClick={() => jump(refRow.file_id, refRow.start_line)}
      >
        {refRow.id} · {refRow.path} · L{refRow.start_line}–{refRow.end_line}{" "}
        {refRow.symbol}
      </a>
      <button
        className="refresh"
        aria-expanded={open}
        onClick={() => set(!open)}
      >
        Source excerpt
      </button>
      {open &&
        (data.isError ? (
          <p role="alert">Evidence unavailable.</p>
        ) : data.data ? (
          <pre tabIndex={0}>{data.data.text}</pre>
        ) : (
          <p>Reading source…</p>
        ))}
    </div>
  );
}

// EventSource cannot supply the application's required X-RepoMind header.
async function stream(
  endpoint: string,
  signal: AbortSignal,
  update: (p: Progress) => void,
  fragment: (s: string) => void,
) {
  let last = 0;
  for (let attempt = 0; attempt < 3 && !signal.aborted; attempt++) {
    try {
      const response = await fetch("/api/v1" + endpoint + "/stream", {
        signal,
        credentials: "same-origin",
        cache: "no-store",
        headers: { "X-RepoMind": "1", "Last-Event-ID": String(last) },
      });
      if (response.status === 401) switchSession(null, false);
      if (!response.ok || !response.body) return;
      const reader = response.body
        .pipeThrough(new TextDecoderStream())
        .getReader();
      let buffer = "";
      try {
        while (!signal.aborted) {
          const part = await reader.read();
          if (part.done) break;
          buffer += part.value;
          const blocks = buffer.split("\n\n");
          buffer = blocks.pop() ?? "";
          for (const block of blocks) {
            const event = /^event: (.+)$/m.exec(block)?.[1];
            const payload = JSON.parse(
              /^data: (.+)$/m.exec(block)?.[1] ?? "{}",
            );
            const id = Number(/^id: (\d+)/m.exec(block)?.[1] ?? 0);
            if (event === "closed" || event === "terminal") return;
            if (event === "progress") update(payload);
            if (event === "fragment" && id > last) {
              fragment(payload.text);
              last = id;
            }
          }
        }
      } finally {
        await reader.cancel();
      }
    } catch {
      if (signal.aborted) return;
    }
    await new Promise((resolve) => setTimeout(resolve, 800));
  }
}

function Execution({
  user,
  endpoint,
  jump,
}: {
  user: Account;
  endpoint: string;
  jump: Props["jump"];
}) {
  const run = useRead<Run>(user, endpoint);
  const [progress, update] = useState<Progress>();
  const [preview, append] = useState("");
  const [lost, mark] = useState(false);
  const active = run.data?.done === false;
  const refresh = run.refetch;
  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    void stream(endpoint, controller.signal, update, (s) =>
      append((prev) => prev + s),
    ).finally(() => {
      if (!controller.signal.aborted)
        void refresh().then((r) => mark(!r.data?.done));
    });
    return () => controller.abort();
  }, [active, endpoint, refresh]);
  const cancel = useMutation({
    mutationFn: () => api(endpoint + "/cancel", "POST", {}, user),
    onSuccess: () => refresh(),
  });
  if (run.isError) return <p role="alert">{run.error.message}</p>;
  if (!run.data) return <p>Reading run…</p>;
  const data = run.data;
  const live = active && progress ? progress : data;
  const result = data.result;
  const answer = result?.answer;
  const cited = data.evidence.find((r) => r.id === answer?.evidence);
  const issue = data.objective === "investigate";
  return (
    <section className="ai-run" aria-label="Run details">
      <div className="ingest-row">
        <strong>
          {issue ? "Investigation" : "Question"} · {data.commit.slice(0, 12)}
        </strong>
        <span role="status">{result?.status ?? live.state}</span>
        {active ? (
          <button
            className="refresh"
            disabled={cancel.isPending}
            onClick={() => cancel.mutate()}
          >
            Cancel run
          </button>
        ) : (
          <span>{(data.elapsed_ms / 1000).toFixed(2)} s</span>
        )}
      </div>
      <p>{data.question}</p>
      {active && lost && (
        <p className="warning">
          Stream interrupted. Checking saved status periodically.
        </p>
      )}
      {active && preview && <p role="status">Receiving response… {preview}</p>}
      {(cancel.isError || data.error) && (
        <p role="alert">
          {cancel.error?.message ?? data.error?.replaceAll("_", " ")}
        </p>
      )}
      {result?.status === "abstained" && (
        <p className="warning">
          Insufficient verified evidence · {result.reason.replaceAll("_", " ")}.
          Try naming a declaration or narrowing the path.
        </p>
      )}
      {issue &&
        result?.branches?.map((branch) => {
          const source = data.evidence.find((r) => r.id === branch.evidence);
          if (!source) return null;
          return (
            <div
              className="ai-branch"
              key={branch.evidence + ":" + branch.guard_line}
            >
              <strong>
                Failure branch to check{" "}
                {branch.assessment && " · " + branch.assessment}
              </strong>
              <p>
                A condition on L{branch.guard_line} precedes an exception on L
                {branch.exception_line}. Check whether the reported input takes
                this branch.
              </p>
              {branch.error_match !== null && (
                <small>
                  {branch.error_match
                    ? "The exception line contains the reported error text."
                    : "The reported error text is absent from this exception line."}
                </small>
              )}
              <Evidence
                user={user}
                endpoint={endpoint}
                refRow={source}
                snapshot={data.snapshot_id}
                jump={jump}
                expanded
              />
              {branch.related.length > 0 && (
                <small>Declarations matching names in the condition</small>
              )}
              {branch.related.map((key) => {
                const related = data.evidence.find((r) => r.id === key);
                return (
                  related && (
                    <Evidence
                      key={key}
                      user={user}
                      endpoint={endpoint}
                      refRow={related}
                      snapshot={data.snapshot_id}
                      jump={jump}
                    />
                  )
                );
              })}
              <small>
                Compare a failing input with one that passes the condition
                before changing the code. This text match cannot establish
                runtime behavior.
              </small>
            </div>
          );
        })}
      {answer?.summary && cited && (
        <div className="ai-card">
          <strong>
            {issue
              ? "Possible cause · unconfirmed"
              : answer.origin === "source only"
                ? "Source observation"
                : "Generated interpretation"}
          </strong>
          <p>
            {answer.observations?.length
              ? answer.summary.split("\n")[0]
              : answer.summary}
          </p>
          {issue && answer.origin && <small>{answer.origin}</small>}
          {issue && (
            <small>
              Inspect first ·{" "}
              {result?.candidates
                .map((id) => data.evidence.find((r) => r.id === id))
                .map((r) => r && [r.path, r.symbol].filter(Boolean).join(" "))
                .join(" · ")}
            </small>
          )}
          <b>Observed source</b>
          {(answer.citations ?? [cited.id]).map((key) => {
            const ref = data.evidence.find((r) => r.id === key);
            return (
              ref && (
                <div key={key}>
                  {answer.observations
                    ?.filter((o) => o.evidence === key)
                    .map((o, i) => (
                      <pre key={i}>{o.text}</pre>
                    ))}
                  <Evidence
                    user={user}
                    endpoint={endpoint}
                    refRow={ref}
                    snapshot={data.snapshot_id}
                    jump={jump}
                    expanded={
                      !answer.observations?.length &&
                      !result?.branches?.some((b) => b.evidence === key)
                    }
                  />
                </div>
              )
            );
          })}
          {issue && (
            <>
              <b>Suggested correction</b>
              <p>{answer.fix}</p>
              <b>Test to add</b>
              <p>{answer.test}</p>
            </>
          )}
          <small>{result?.uncertainty}</small>
        </div>
      )}
      {!!result?.missing?.length && (
        <p>Missing declarations · {result.missing.join(", ")}</p>
      )}
      {result && data.evidence.length > 0 && (
        <details>
          <summary>
            {issue
              ? "Potentially affected files and symbols"
              : "Inspected evidence"}
          </summary>
          {data.evidence.map((r) => (
            <Evidence
              key={r.id}
              user={user}
              endpoint={endpoint}
              refRow={r}
              snapshot={data.snapshot_id}
              jump={jump}
            />
          ))}
        </details>
      )}
      <details open={active}>
        <summary>Execution timeline · {live.events.length} events</summary>
        <ol>
          {live.events.map((e, i) => (
            <li key={i}>
              {e.name} {e.mode} · {e.outcome}{" "}
              {e.count != null && " · " + e.count + " matches"}{" "}
              {e.ms != null && " · " + e.ms + " ms"}{" "}
              {e.output_tokens && " · " + e.output_tokens + " tokens"}
            </li>
          ))}
        </ol>
        {data.graph.map((r, i) => (
          <small key={i}>
            {r.source_path ?? "Unknown"} L{r.line} →{" "}
            {r.target_path ?? "Unresolved"} · {r.kind} · {r.resolution}{" "}
          </small>
        ))}
      </details>
    </section>
  );
}

export function Assistant({ user, path, semantic, jump }: Props) {
  const root = path + "/assistant";
  const [question, edit] = useState("");
  const [error, describe] = useState("");
  const [task, setTask] = useState("ask");
  const [mode, choose] = useState(semantic ? "vector" : "keyword");
  const [prefix, filter] = useState("");
  const [conversation, select] = useState("");
  const [id, view] = useState("");
  const [show, toggle] = useState(false);
  const status = useRead<{ model: string; available: boolean }>(
    user,
    root + "/model",
  );
  const threads = useRead<{ items: { id: string; created_at: string }[] }>(
    user,
    root + "/conversations",
  );
  const history = useRead<{ items: Item[] }>(
    user,
    conversation ? root + "/conversations/" + conversation : "",
  );
  const send = useMutation({
    gcTime: 0,
    mutationFn: async () => {
      const cid =
        conversation ||
        (await api<{ id: string }>(root + "/conversations", "POST", {}, user))
          .id;
      const result = await api<{ id: string }>(
        root + "/runs/" + task,
        "POST",
        {
          question,
          error: task === "investigate" ? error : "",
          conversation_id: cid,
          mode,
          prefix,
        },
        user,
        crypto.randomUUID(),
      );
      return { cid, id: result.id };
    },
    onSuccess: ({ cid, id }) => {
      select(cid);
      view(id);
      edit("");
      describe("");
      void threads.refetch();
      void client.invalidateQueries({
        queryKey: ["repository", user.id, root + "/conversations/" + cid],
      });
    },
  });
  return (
    <section
      id="assistant"
      className="ai-panel"
      aria-label="Repository assistant"
    >
      <div className="ingest-row">
        <strong>Repository assistant</strong>
        <span className={status.data?.available ? "accent" : "muted"}>
          {status.isPending
            ? "Checking local model…"
            : status.data?.available
              ? "Local Qwen Coder · ready"
              : "Local generator unavailable"}
        </span>
        <button
          className="refresh"
          aria-expanded={show}
          onClick={() => toggle(!show)}
        >
          AI evaluation
        </button>
      </div>
      {show && <Comparison user={user} root={root} />}
      <div className="ingest-row">
        <select
          aria-label="Conversation"
          value={conversation}
          onChange={(e) => {
            select(e.target.value);
            view("");
          }}
        >
          <option value="">New conversation</option>
          {threads.data?.items.map((t) => (
            <option key={t.id} value={t.id}>
              {new Date(t.created_at).toLocaleString()} · {t.id.slice(0, 6)}
            </option>
          ))}
        </select>
        {conversation && (
          <select
            aria-label="Saved runs"
            value={id}
            onChange={(e) => view(e.target.value)}
          >
            <option value="">Select a run</option>
            {history.data?.items.map((r) => (
              <option key={r.id} value={r.id}>
                {r.question}
              </option>
            ))}
          </select>
        )}
      </div>
      {(history.isError || threads.isError) && (
        <p role="alert">History unavailable.</p>
      )}
      <McpGrant user={user} path={path} />
      <GitHubInput
        user={user}
        path={path}
        kind="issues"
        onLoadText={(v) => {
          edit(v);
          setTask("investigate");
          describe("");
          select("");
          view("");
        }}
      />
      <form
        className="fields"
        onSubmit={(e) => {
          e.preventDefault();
          send.mutate();
        }}
      >
        <div className="ingest-row">
          <select
            aria-label="Assistant task"
            value={task}
            onChange={(e) => setTask(e.target.value)}
          >
            <option value="ask">Ask about code</option>
            <option value="investigate">Investigate an issue</option>
          </select>
          <select
            aria-label="Retrieval policy"
            value={mode}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="keyword">BM25</option>
            {semantic && (
              <>
                <option value="vector">Vector</option>
                <option value="hybrid">Hybrid</option>
                <option value="dependency_hybrid">Hybrid + dependencies</option>
              </>
            )}
          </select>
        </div>
        <textarea
          aria-label="Question or issue"
          placeholder="Ask a self-contained question or paste a bug report. Omit secrets."
          value={question}
          maxLength={900}
          rows={3}
          onChange={(e) => edit(e.target.value)}
        />
        {task === "investigate" && (
          <input
            aria-label="Error message"
            maxLength={250}
            value={error}
            onChange={(e) => describe(e.target.value)}
            placeholder="Optional error message"
          />
        )}
        <div className="ingest-row">
          <input
            aria-label="Assistant path prefix"
            placeholder="Optional path prefix"
            value={prefix}
            maxLength={256}
            onChange={(e) => filter(e.target.value)}
          />
          <button
            className="primary"
            disabled={
              !question.trim() || send.isPending || !status.data?.available
            }
          >
            {task === "ask" ? "Ask assistant" : "Investigate"}
          </button>
        </div>
      </form>
      {send.isError && <p role="alert">{send.error.message}</p>}
      {id && (
        <Execution
          key={id}
          user={user}
          endpoint={root + "/runs/" + id}
          jump={jump}
        />
      )}
    </section>
  );
}
