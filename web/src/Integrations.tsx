import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, ApiError, type Account, type Repository } from "./client";
type Props = { user: Account; path: string };
type Item = {
  title: string;
  number: number;
  state: string;
  snapshot_commit: string;
  description?: string;
  truncated?: boolean;
  base?: string;
  head?: string;
  merge_base?: string;
  count?: number;
  files?: { path: string; status: string; available: boolean }[];
  patch?: string;
  reason?: string;
};

function useRepo({ user, path }: Props) {
  const repo = path.split("/snapshots/")[0]!;
  return useQuery({
    queryKey: ["repository", user.id, repo],
    queryFn: () => api<Repository>(repo),
  });
}
export function GitHubInput(
  props: Props & { kind: "pull" | "issues"; onLoadText: (v: string) => void },
) {
  const { user, path, kind, onLoadText } = props;
  const repo = useRepo(props);
  const [url, set] = useState("");
  const load = useMutation({
    mutationFn: () =>
      api<Item>(path + "/analysis/github", "POST", { url, kind }, user),
    gcTime: 0,
  });
  if (repo.isError || repo.data?.source_kind !== "github") return null;
  const name = kind === "pull" ? "pull request" : "issue";
  const item = load.data;
  return (
    <details className="review-file">
      <summary>Import public GitHub {name}</summary>
      <input
        aria-label={"GitHub " + name + " URL"}
        placeholder="Repository URL with item number, or number"
        value={url}
        maxLength={256}
        disabled={load.isPending}
        onChange={(e) => {
          set(e.target.value.trim());
          load.reset();
        }}
      />
      <button
        className="refresh"
        type="button"
        disabled={!url || load.isPending}
        onClick={() => load.mutate()}
      >
        {load.isPending ? "Fetching…" : "Fetch " + name}
      </button>
      {load.isError && (
        <p role="alert">
          {load.error instanceof ApiError && load.error.status === 422
            ? "Check the repository and number. Item unavailable, unsafe or changed during import."
            : load.error.message}
        </p>
      )}
      {item && (
        <div style={{ overflowWrap: "anywhere" }}>
          <strong>
            #{item.number} · {item.title} · {item.state}
          </strong>
          <small>Selected commit {item.snapshot_commit}</small>
          {item.base && (
            <>
              <small>Base {item.base}</small>
              <small>Head {item.head}</small>
              <small>Merge base {item.merge_base ?? "Unavailable"}</small>
              <p>{item.count} changed files</p>
              {item.files?.map((f) => (
                <small key={f.path}>
                  {f.status} · {f.path}
                  {!f.available && " · No patch"}
                </small>
              ))}
            </>
          )}
          {item.reason && <p role="alert">{item.reason}</p>}
          {item.truncated && <p>First 900 characters only.</p>}
          {(item.patch || item.description) && (
            <button
              type="button"
              className="refresh"
              onClick={() => onLoadText(item.patch || item.description!)}
            >
              {item.patch
                ? "Load diff into review"
                : "Load issue into investigation"}
            </button>
          )}
        </div>
      )}
    </details>
  );
}
export function McpGrant(props: Props) {
  const repo = useRepo(props);
  const grant = useMutation({
    gcTime: 0,
    mutationFn: async (issue: boolean) => {
      let fingerprint = null;
      if (issue) {
        const token =
          "rm_" +
          btoa(
            String.fromCharCode(...crypto.getRandomValues(new Uint8Array(32))),
          )
            .replaceAll("+", "-")
            .replaceAll("/", "_")
            .replace(/=+$/, "");
        fingerprint = Array.from(
          new Uint8Array(
            await crypto.subtle.digest(
              "SHA-256",
              new TextEncoder().encode(token),
            ),
          ),
        )
          .map((v) => v.toString(16).padStart(2, "0"))
          .join("");
        await navigator.clipboard.writeText(token);
      }
      return api<{ repository: string; snapshot: string; active: boolean }>(
        props.path + "/analysis/mcp-grant",
        "POST",
        { fingerprint },
        props.user,
      );
    },
  });
  if (repo.isError || repo.data?.role !== "owner") return null;
  return (
    <details>
      <summary>MCP access</summary>
      <p>
        One hour of read-only access to this indexed snapshot. Your assistant
        can read source. Use a trusted client and clear the clipboard after
        setup.
      </p>
      {[true, false].map((issue) => (
        <button
          type="button"
          className="refresh"
          key={String(issue)}
          disabled={grant.isPending}
          onClick={() => grant.mutate(issue)}
        >
          {issue ? "Copy new MCP token" : "Revoke this session’s token"}
        </button>
      ))}
      {grant.error && <p role="alert">{grant.error.message}</p>}
      {grant.data && (
        <p style={{ overflowWrap: "anywhere" }}>
          {grant.data.active ? "Copied" : "Revoked"} · Repository{" "}
          {grant.data.repository} · Snapshot {grant.data.snapshot}
        </p>
      )}
    </details>
  );
}
