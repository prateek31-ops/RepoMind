import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowUpRight,
  Box,
  Check,
  CheckCircle2,
  ChevronRight,
  CircleAlert,
  Clock3,
  Copy,
  Database,
  GitBranch,
  Layers3,
  RefreshCw,
  Terminal,
  Workflow,
} from "lucide-react";
import { fetchStatus, isReady, type Status } from "./api";

const checks = [
  {
    id: "database",
    label: "PostgreSQL",
    role: "Database",
    icon: Database,
    detail:
      "Checks that the API can open a database session and execute a query.",
  },
  {
    id: "vector",
    label: "pgvector",
    role: "Vector extension",
    icon: Box,
    detail:
      "Checks the installed extension version and computes cosine distance between two test vectors.",
  },
  {
    id: "schema_current",
    label: "Alembic",
    role: "Database schema",
    icon: GitBranch,
    detail:
      "Checks the active migration revision and read access to the worker check history.",
  },
  {
    id: "redis",
    label: "Redis",
    role: "Message broker",
    icon: Layers3,
    detail: "Sends an authenticated ping to the broker used by Celery.",
  },
] as const;

function CheckList({ status }: { status: Status | undefined }) {
  return (
    <section className="panel">
      <h2>Readiness checks</h2>
      {checks.map(({ id, label, role, icon: Icon, detail }) => {
        const passed = status?.[id];
        const unknown =
          passed === undefined ||
          (!status?.database && (id === "schema_current" || id === "vector"));
        return (
          <details key={id}>
            <summary className="flex items-center gap-3">
              <span className="tile">
                <Icon size={18} />
              </span>
              <span className="service">{label}</span>
              <span className="muted role">{role}</span>
              <span
                className={
                  "result ml-auto flex items-center gap-1.5 " +
                  (unknown ? "muted" : passed ? "accent" : "warning")
                }
              >
                {unknown ? (
                  "Unknown"
                ) : passed ? (
                  <>
                    <CheckCircle2 size={15} />
                    Passed
                  </>
                ) : (
                  <>
                    <CircleAlert size={15} />
                    Failed
                  </>
                )}
              </span>
              <ChevronRight className="chevron" size={16} />
            </summary>
            <p>{detail}</p>
          </details>
        );
      })}
    </section>
  );
}

const command = "python infra/compose.py exec api python -m repomind.probe";

function WorkerCard({ status }: { status: Status | undefined }) {
  const [copied, setCopied] = useState<"idle" | "copied" | "manual">("idle");
  const probe = status?.last_probe;
  const available = status?.schema_current;
  async function copy() {
    try {
      await navigator.clipboard.writeText(command);
      setCopied("copied");
    } catch {
      setCopied("manual");
    }
    setTimeout(() => setCopied("idle"), 2500);
  }
  return (
    <section className="panel worker">
      <h2 className="flex items-center gap-2.5">
        <Workflow size={19} />
        Worker check
      </h2>
      <div className="worker-body">
        <div className="flex items-center justify-between gap-2">
          <strong>Celery</strong>
          <span
            className={
              "pill " +
              (probe?.state === "succeeded"
                ? "accent"
                : probe?.state === "failed"
                  ? "warning"
                  : "muted")
            }
          >
            {available ? (probe?.state ?? "No runs") : "Unknown"}
          </span>
        </div>
        <p>
          {probe
            ? "Last requested " + new Date(probe.queued_at).toLocaleString()
            : available
              ? "No worker check has been requested yet."
              : "Check history is unavailable."}
        </p>
        <p>
          Run this command from the project root to verify the queue and worker.
        </p>
        <div className="command flex items-start gap-2">
          <Terminal size={15} />
          <code>{command}</code>
          <button
            type="button"
            onClick={() => void copy()}
            aria-label="Copy worker command"
            title="Copy worker command"
          >
            {copied === "copied" ? <Check size={16} /> : <Copy size={16} />}
          </button>
        </div>
        <span role="status" className="copy-note">
          {copied === "manual"
            ? "Select and copy the command manually."
            : copied === "copied"
              ? "Copied"
              : ""}
        </span>
      </div>
    </section>
  );
}

export function StatusPage() {
  const query = useQuery({
    queryKey: ["system", "status"],
    queryFn: ({ signal }) => fetchStatus(signal),
  });
  const status = query.isError ? undefined : query.data;
  const ready = status && isReady(status);
  const title = query.isPending
    ? "Checking API"
    : !status
      ? "API unreachable"
      : ready
        ? "API ready"
        : "API not ready";
  const explanation = query.isPending
    ? "Waiting for the first response."
    : !status
      ? "Check the API connection and try again."
      : ready
        ? "All required dependencies passed their checks."
        : "One or more required checks did not pass.";
  return (
    <>
      <div className="heading flex items-center justify-between gap-3">
        <h1>System status</h1>
        <button
          className="refresh flex items-center gap-2"
          onClick={() => void query.refetch()}
          disabled={query.isFetching}
        >
          <RefreshCw
            size={15}
            className={query.isFetching ? "motion-safe:animate-spin" : ""}
          />{" "}
          Refresh
        </button>
      </div>
      <section
        className={"hero " + (!ready && !query.isPending ? "degraded" : "")}
        aria-live="polite"
      >
        <div>
          <h2 className="flex items-center gap-4">
            <span className="dot" />
            {title}
          </h2>
          <p>{explanation}</p>
          <div className="timestamp flex items-center gap-2">
            <Clock3 size={14} />
            {query.dataUpdatedAt
              ? "Last response at " +
                new Date(query.dataUpdatedAt).toLocaleTimeString()
              : "Awaiting response"}
          </div>
        </div>
        <img src="/stack.svg" alt="" />
      </section>
      <div className="panels grid items-start">
        <CheckList status={status} />
        <WorkerCard status={status} />
      </div>
      <footer className="flex flex-wrap items-center gap-5">
        <span>Refreshes every 30 seconds</span>
        <a
          className="ml-auto"
          href="/health/live"
          target="_blank"
          rel="noreferrer"
        >
          Liveness <ArrowUpRight size={14} />
        </a>
        <a href="/health/ready" target="_blank" rel="noreferrer">
          Readiness <ArrowUpRight size={14} />
        </a>
      </footer>
    </>
  );
}
