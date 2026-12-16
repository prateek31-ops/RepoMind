import { useState, useEffect } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import {
  FileText,
  Folder,
  GitCommitHorizontal,
  Play,
  ChevronRight,
} from "lucide-react";
import { api, client, type Account, type Repository } from "./client";
import "./ingestion.css";
import { Intelligence } from "./Intelligence";

type Props = { user: Account; repo: Repository; path: string };
type Page<T> = { items: T[]; next_offset: number | null };
type Attempt = { number: number; started_at: string; outcome: string | null };
type Job = {
  id: string;
  state: string;
  attempt: number;
  done: number;
  total: number | null;
  branch: string | null;
  requested_ref: string | null;
  error: string | null;
  finished_at: string | null;
  snapshot_id: string | null;
  cache_hit: boolean;
  created_at: string;
};
type Stats = {
  id: string;
  branch: string;
  commit_oid: string;
  included: number;
  excluded: number;
  processed: number;
  reused: number;
  total_bytes: number;
  changes: Record<string, number>;
  exclusions: Record<string, number>;
};
type Node = { name: string; file_id: string | null };
type Source = {
  path: string;
  text: string;
  start_line: number;
  next_byte: number | null;
};
const reasons: Record<string, string> = {
  ref_missing: "The branch could not be found.",
  repository_unavailable: "Check the URL and public visibility.",
  local_not_approved: "This local source needs operator approval.",
  rate_limited: "GitHub rate limit reached.",
  unsafe_path: "An unsafe path prevented publication.",
  network: "The source provider could not be reached.",
  request_limit: "The GitHub request budget was reached.",
  timeout: "The ingestion deadline expired.",
  access_revoked: "The requesting account lost permission.",
};

function useRecord<T>(user: Account, path: string) {
  return useQuery({
    queryKey: ["repository", user.id, path],
    queryFn: () => api<T>(path),
  });
}

function Pager({
  offset,
  next,
  move,
  step = 20,
}: {
  offset: number;
  next: number | null;
  move: (n: number) => void;
  step?: number;
}) {
  if (!offset && next === null) return null;
  return (
    <div className="ingest-actions">
      <button
        className="refresh"
        disabled={!offset}
        onClick={() => move(Math.max(0, offset - step))}
      >
        Previous
      </button>
      <button
        className="refresh"
        disabled={next === null}
        onClick={() => next !== null && move(next)}
      >
        Next
      </button>
    </div>
  );
}

function citation() {
  const match =
    /^#evidence=([a-f0-9-]{36}),([a-f0-9-]{36}),([1-9][0-9]{0,6})$/.exec(
      window.location.hash,
    );
  return {
    snapshot: match?.[1] ?? "",
    file: match?.[2] ?? "",
    line: Number(match?.[3] ?? 1),
  };
}

export function Ingestion({ user, repo, path }: Props) {
  const [offset, setOffset] = useState(0);
  const [selected, select] = useState("");
  const [branch, setBranch] = useState("");
  const [chosen, choose] = useState(() => citation().snapshot);
  const [snapOffset, setSnapOffset] = useState(0);
  const jobsPath = path + "/index-jobs";
  const jobs = useQuery({
    queryKey: ["repository", user.id, jobsPath, offset],
    queryFn: () => api<Page<Job>>(jobsPath + "?limit=20&offset=" + offset),
    refetchInterval: (q) =>
      q.state.data?.items.some((j) => !j.finished_at) ? 1200 : 15000,
  });
  const first = jobs.data?.items[0];
  const active = offset === 0 && first && !first.finished_at;
  const current = jobs.data?.items.find((j) => j.id === selected) ?? first;
  const stamp = first?.finished_at;
  useEffect(() => {
    if (stamp)
      void client.invalidateQueries({
        queryKey: ["repository", user.id, path],
        exact: true,
      });
  }, [stamp, user.id, path]);
  const snaps = useQuery({
    queryKey: ["repository", user.id, path + "/snapshots", snapOffset, stamp],
    queryFn: () =>
      api<Page<Stats>>(path + "/snapshots?limit=20&offset=" + snapOffset),
  });
  const pinned = useQuery({
    queryKey: ["repository", user.id, path + "/snapshots/" + chosen],
    queryFn: () => api<Stats>(path + "/snapshots/" + chosen),
    enabled:
      !!chosen &&
      !snaps.isPending &&
      !snaps.data?.items.some((s) => s.id === chosen),
  });
  const recent =
    snaps.data?.items.find((s) => s.id === chosen) ??
    (chosen ? pinned.data : undefined) ??
    snaps.data?.items.find((s) => s.id === first?.snapshot_id) ??
    snaps.data?.items[0];
  const command = useMutation({
    mutationFn: ({ action, key }: { action: string; key: string }) =>
      api<Job>(
        jobsPath + action,
        "POST",
        !action && branch ? { branch } : {},
        user,
        key,
      ),
    onSuccess: async (job) => {
      setOffset(0);
      select(job.id);
      choose("");
      setSnapOffset(0);
      await client.invalidateQueries({ queryKey: ["repository", user.id] });
    },
  });
  const canWrite = repo.role !== "viewer";
  const send = (action: string) =>
    command.mutate({ action, key: crypto.randomUUID() });
  return (
    <section
      id="snapshots"
      className="panel ingestion"
      aria-label="Source snapshots"
    >
      <h2>Source snapshots</h2>
      <div className="ingestion-body">
        {canWrite && (
          <form
            className="fields ingest-row"
            onSubmit={(e) => {
              e.preventDefault();
              send("");
            }}
          >
            <label>
              Branch to ingest
              <input
                placeholder={repo.default_ref ?? "Use source default"}
                value={branch}
                maxLength={120}
                onChange={(e) => setBranch(e.target.value)}
              />
            </label>
            <button
              className="primary"
              disabled={!!active || command.isPending || jobs.isPending}
            >
              <Play size={15} />
              Start ingestion
            </button>
          </form>
        )}
        {command.isError && (
          <p role="alert" className="warning">
            {command.error.message}
          </p>
        )}
        {jobs.isError ? (
          <p role="alert">{jobs.error.message}</p>
        ) : jobs.isPending ? (
          <p>Checking jobs…</p>
        ) : (
          <>
            {current && (
              <div className="job-section">
                <div className="ingest-row">
                  <select
                    aria-label="Job history"
                    value={current.id}
                    onChange={(e) => select(e.target.value)}
                  >
                    {jobs.data.items.map((j) => (
                      <option value={j.id} key={j.id}>
                        {j.branch ?? j.requested_ref ?? "Default"} ·{" "}
                        {new Date(j.created_at).toLocaleString(undefined, {
                          dateStyle: "short",
                          timeStyle: "short",
                        })}{" "}
                        · {j.state}
                      </option>
                    ))}
                  </select>
                  {canWrite && !current.finished_at && (
                    <button
                      className="refresh"
                      disabled={command.isPending}
                      onClick={() => send("/" + current.id + "/cancel")}
                    >
                      Cancel job
                    </button>
                  )}
                  {canWrite && current.state === "failed" && (
                    <button
                      className="refresh"
                      disabled={!!active || command.isPending}
                      onClick={() => send("/" + current.id + "/retry")}
                    >
                      Retry job
                    </button>
                  )}
                </div>
                <p role="status" className="job-status">
                  {current.state.replaceAll("_", " ")} · Attempt{" "}
                  {current.attempt}
                  {current.cache_hit
                    ? " · Existing snapshot reused"
                    : current.total === null
                      ? ""
                      : " · " +
                        current.done +
                        " / " +
                        current.total +
                        " entries"}
                </p>
                {current.error && (
                  <p className="warning">
                    {reasons[current.error] ??
                      current.error.replaceAll("_", " ")}
                  </p>
                )}
                {!current.finished_at && (
                  <progress
                    aria-label="Entries processed"
                    value={current.total ? current.done : undefined}
                    max={current.total || 1}
                  />
                )}
                <Attempts
                  key={current.id + current.state + current.attempt}
                  user={user}
                  path={jobsPath + "/" + current.id}
                />
              </div>
            )}
            <Pager
              offset={offset}
              next={jobs.data.next_offset}
              move={(n) => {
                setOffset(n);
                select("");
              }}
            />
          </>
        )}
        {chosen && pinned.isError ? (
          <p role="alert">{pinned.error.message}</p>
        ) : snaps.isError ? (
          <p role="alert">{snaps.error.message}</p>
        ) : snaps.isPending || pinned.isLoading ? (
          <p>Loading snapshots…</p>
        ) : (
          <>
            {recent ? (
              <>
                <div className="ingest-row">
                  <GitCommitHorizontal size={20} className="accent" />
                  <select
                    aria-label="Select snapshot"
                    value={recent.id}
                    onChange={(e) => choose(e.target.value)}
                  >
                    {(chosen &&
                    pinned.data &&
                    !snaps.data.items.some((s) => s.id === chosen)
                      ? [pinned.data, ...snaps.data.items]
                      : snaps.data.items
                    ).map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.branch} · {s.commit_oid.slice(0, 12)}
                      </option>
                    ))}
                  </select>
                  <Pager
                    offset={snapOffset}
                    next={snaps.data.next_offset}
                    move={(n) => {
                      setSnapOffset(n);
                      choose("");
                    }}
                  />
                </div>
                <Snapshot
                  key={recent.id}
                  user={user}
                  path={path + "/snapshots/" + recent.id}
                  info={recent}
                  canWrite={canWrite && !active}
                />
              </>
            ) : (
              <p className="muted">
                No completed snapshots yet. Files appear after a successful
                ingestion.
              </p>
            )}
          </>
        )}
      </div>
    </section>
  );
}

function Attempts({ user, path }: { user: Account; path: string }) {
  const detail = useRecord<Job & { attempts: Attempt[] }>(user, path);
  return (
    <details>
      <summary>Attempt history</summary>
      {detail.isError ? (
        <p>{detail.error.message}</p>
      ) : detail.isPending ? (
        "Loading…"
      ) : detail.data.attempts.length === 0 ? (
        "Waiting for a worker"
      ) : (
        detail.data.attempts.map((a) => (
          <p key={a.number}>
            #{a.number} · {new Date(a.started_at).toLocaleString()} ·{" "}
            {a.outcome?.replaceAll("_", " ") ?? "running"}
          </p>
        ))
      )}
    </details>
  );
}

function Snapshot({
  canWrite,
  user,
  path,
  info,
}: {
  user: Account;
  path: string;
  info: Stats;
  canWrite: boolean;
}) {
  const [origin, remember] = useState<HTMLElement | null>(null);
  const [prefix, setPrefix] = useState("");
  const [file, setFile] = useState(() =>
    citation().snapshot === info.id ? citation().file : "",
  );
  const [line, setLine] = useState(() =>
    citation().snapshot === info.id ? citation().line : 1,
  );
  useEffect(() => {
    if (citation().snapshot === info.id)
      document.getElementById("pinned-source")?.scrollIntoView();
  }, [info.id]);
  const [offset, setOffset] = useState(0);
  const tree = useRecord<Page<Node>>(
    user,
    path +
      "/tree?" +
      new URLSearchParams({ prefix, limit: "50", offset: String(offset) }),
  );
  function open(folder: string) {
    setPrefix(folder);
    setOffset(0);
    setFile("");
  }
  return (
    <>
      <code className="commit">{info.commit_oid}</code>
      <div className="counts">
        {(["included", "excluded", "processed", "reused"] as const).map((k) => (
          <div key={k}>
            <strong>{info[k]}</strong> {k}
          </div>
        ))}
        <div>
          <strong>{info.total_bytes.toLocaleString()}</strong> bytes
        </div>
      </div>
      <div className="change-counts">
        {["added", "modified", "deleted", "renamed", "unchanged"].map((k) => (
          <span key={k}>
            {info.changes[k] ?? 0} {k}
          </span>
        ))}
      </div>
      {info.excluded > 0 && (
        <details>
          <summary>Exclusion reasons</summary>
          {Object.entries(info.exclusions).map(([k, n]) => (
            <span key={k}>
              {n} {k.replaceAll("_", " ")} ·{" "}
            </span>
          ))}
        </details>
      )}
      <Intelligence
        user={user}
        path={path}
        file={file}
        canWrite={canWrite}
        jump={(id, at) => {
          remember(
            document.activeElement instanceof HTMLElement
              ? document.activeElement
              : null,
          );
          setFile(id);
          setLine(at);
          document
            .getElementById("pinned-source")
            ?.scrollIntoView({ block: "start" });
        }}
      />
      <div className="crumbs" id="pinned-source">
        <button onClick={() => open("")}>Files</button>
        {origin?.isConnected && (
          <button
            className="refresh return-link"
            onClick={() => {
              origin.focus({ preventScroll: true });
              origin.scrollIntoView({ block: "center" });
            }}
          >
            Return to evidence
          </button>
        )}
        {prefix
          .split("/")
          .filter(Boolean)
          .map((p, i, parts) => (
            <button
              key={i}
              onClick={() => open(parts.slice(0, i + 1).join("/") + "/")}
            >
              <ChevronRight size={13} />
              {p}
            </button>
          ))}
      </div>
      {tree.isError ? (
        <p role="alert">{tree.error.message}</p>
      ) : tree.isPending ? (
        <p>Reading directory…</p>
      ) : (
        <div className="explorer">
          <nav aria-label="Snapshot files">
            {!tree.data.items.length && <p>No included files.</p>}
            {tree.data.items.map((node) => (
              <button
                aria-current={node.file_id === file}
                key={node.name}
                onClick={() =>
                  node.file_id
                    ? (remember(null), setLine(1), setFile(node.file_id))
                    : open(prefix + node.name + "/")
                }
              >
                {node.file_id ? (
                  <FileText size={16} />
                ) : (
                  <Folder size={16} className="accent" />
                )}
                {node.name}
              </button>
            ))}
            <Pager
              offset={offset}
              next={tree.data.next_offset}
              move={setOffset}
              step={50}
            />
          </nav>
          {file ? (
            <Viewer
              key={file + ":" + line}
              line={line}
              user={user}
              path={path + "/files/" + file + "/content"}
            />
          ) : (
            <div className="no-file">
              <FileText size={27} />
              Select a file to read its source.
            </div>
          )}
        </div>
      )}
    </>
  );
}

function Viewer({
  user,
  path,
  line,
}: {
  user: Account;
  path: string;
  line: number;
}) {
  const [pages, setPages] = useState<number[]>([0]);
  const result = useRecord<Source>(
    user,
    path + (pages.length === 1 ? "?line=" + line : "?offset=" + pages.at(-1)),
  );
  if (result.isError) return <p role="alert">{result.error.message}</p>;
  if (result.isPending) return <p>Loading file…</p>;
  const data = result.data;
  const lines = data.text.replace(/\n$/, "").split("\n");
  return (
    <div className="file-view">
      <div className="file-head">{data.path}</div>
      {data.text ? (
        <pre tabIndex={0} aria-label="Source code">
          <code>
            {lines.map((sourceLine, i) => (
              <span
                className="source-line"
                data-selected={line === data.start_line + i}
                key={i}
              >
                <span aria-hidden="true">{data.start_line + i}</span>
                {sourceLine}
                {"\n"}
              </span>
            ))}
          </code>
        </pre>
      ) : (
        <p>Empty file</p>
      )}
      {(pages.length > 1 || data.next_byte !== null) && (
        <div className="ingest-actions">
          <button
            disabled={pages.length === 1}
            onClick={() => setPages(pages.slice(0, -1))}
          >
            Previous lines
          </button>
          <button
            disabled={data.next_byte === null}
            onClick={() =>
              data.next_byte !== null && setPages([...pages, data.next_byte])
            }
          >
            More lines
          </button>
        </div>
      )}
    </div>
  );
}
