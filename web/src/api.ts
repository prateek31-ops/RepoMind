export interface WorkerProbe {
  state: "queued" | "running" | "succeeded" | "failed";
  queued_at: string;
  finished_at: string | null;
}

export interface Status {
  database: boolean;
  schema_current: boolean;
  vector: boolean;
  redis: boolean;
  last_probe: WorkerProbe | null;
}

function isProbe(data: unknown): data is WorkerProbe {
  return (
    !!data &&
    typeof data === "object" &&
    "state" in data &&
    typeof data.state === "string" &&
    ["queued", "running", "succeeded", "failed"].includes(data.state) &&
    "queued_at" in data &&
    typeof data.queued_at === "string" &&
    Number.isFinite(Date.parse(data.queued_at)) &&
    "finished_at" in data &&
    (data.finished_at === null ||
      (typeof data.finished_at === "string" &&
        Number.isFinite(Date.parse(data.finished_at))))
  );
}

function isStatus(data: unknown): data is Status {
  return (
    !!data &&
    typeof data === "object" &&
    "database" in data &&
    typeof data.database === "boolean" &&
    "schema_current" in data &&
    typeof data.schema_current === "boolean" &&
    "vector" in data &&
    typeof data.vector === "boolean" &&
    "redis" in data &&
    typeof data.redis === "boolean" &&
    "last_probe" in data &&
    (data.last_probe === null || isProbe(data.last_probe))
  );
}

export async function fetchStatus(signal: AbortSignal): Promise<Status> {
  const response = await fetch("/api/v1/status", {
    signal: AbortSignal.any([signal, AbortSignal.timeout(8500)]),
    cache: "no-store",
  });
  if (!response.ok) throw new Error("API unavailable");
  const payload: unknown = await response.json();
  if (!isStatus(payload)) throw new Error("Unexpected API response");
  return payload;
}

export function isReady(status: Status): boolean {
  return (
    status.database && status.schema_current && status.vector && status.redis
  );
}
