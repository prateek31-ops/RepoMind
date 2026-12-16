import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Archive,
  ArrowLeft,
  BookMarked,
  ChevronRight,
  FolderGit2,
  GitBranch,
  Plus,
  Search,
} from "lucide-react";
import { api, ApiError, client, type Account, type Repository } from "./client";
import { AccountId } from "./Identity";
import { AccessPanel } from "./AccessPanel";
import { Sections } from "./Sections";
import { Ingestion } from "./Ingestion";

type Props = { user: Account };
type Page = { items: Repository[]; next_cursor: string | null };

function Back() {
  return (
    <Link className="back" to="/repositories">
      <ArrowLeft size={15} />
      Repositories
    </Link>
  );
}

export function Dashboard({ user }: Props) {
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("");
  const [pages, setPages] = useState<string[]>([]);
  const filter = new URLSearchParams({ limit: "10", q: query });
  if (kind) filter.set("source_kind", kind);
  if (pages.length) filter.set("cursor", pages.at(-1)!);
  const path = "/repositories?" + filter.toString();
  const list = useQuery({
    queryKey: ["repository", user.id, path],
    queryFn: () => api<Page>(path),
  });
  const next = list.data?.next_cursor;
  return (
    <>
      <div className="heading workspace-heading flex justify-between items-center gap-3">
        <div>
          <h1>Repositories</h1>
          <p className="muted source-name">
            Select a project to explore its snapshots, dependencies and reviews.
          </p>
        </div>
        <Link className="primary" to="/repositories/new">
          <Plus size={17} />
          Add repository
        </Link>
      </div>
      <div className="toolbar">
        <div className="search">
          <Search size={17} />
          <input
            type="search"
            placeholder="Find a repository"
            aria-label="Find a repository"
            maxLength={80}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPages([]);
            }}
          />
        </div>
        <select
          aria-label="Filter by source"
          value={kind}
          onChange={(e) => {
            setKind(e.target.value);
            setPages([]);
          }}
        >
          <option value="">All sources</option>
          <option value="github">GitHub</option>
          <option value="local">Local</option>
        </select>
      </div>
      <section className="panel repo-list" aria-label="Repository list">
        {list.isPending ? (
          <p className="empty">Loading repositories…</p>
        ) : list.isError ? (
          <p className="empty warning" role="alert">
            {list.error.message}{" "}
            <button onClick={() => void list.refetch()}>Retry</button>
          </p>
        ) : list.data.items.length === 0 ? (
          <div className="empty">
            <FolderGit2 size={38} strokeWidth={1.4} className="accent" />
            <h2>
              {query || kind || pages.length
                ? "No matching repositories"
                : "No repositories yet"}
            </h2>
            <p>
              {query || kind || pages.length
                ? "Try a different search or filter."
                : "Register a public GitHub source or an approved local ID to get started."}
            </p>
          </div>
        ) : (
          list.data.items.map((repo) => (
            <Link
              className="repo-row"
              to={"/repositories/" + repo.id}
              key={repo.id}
            >
              <span className="tile">
                <BookMarked size={18} />
              </span>
              <div className="repo-name">
                <strong>{repo.display_name}</strong>
                <small>
                  {repo.source_kind === "github" ? "GitHub" : "Local"} ·{" "}
                  {repo.source_locator}
                </small>
              </div>
              <small className="repo-status">
                <GitBranch size={14} />
                {repo.indexing_status === "ready"
                  ? "Snapshot ready"
                  : repo.indexing_status.replaceAll("_", " ")}
              </small>
              <span className="pill">{repo.role}</span>
              <ChevronRight size={17} />
            </Link>
          ))
        )}
      </section>
      {(pages.length > 0 || next) && (
        <div className="pager">
          <button
            className="refresh"
            disabled={!pages.length}
            onClick={() => setPages(pages.slice(0, -1))}
          >
            Previous
          </button>
          <span>Page {pages.length + 1}</span>
          <button
            className="refresh"
            disabled={!next}
            onClick={() => next && setPages([...pages, next])}
          >
            Next
          </button>
        </div>
      )}
      <AccountId user={user} />
    </>
  );
}

function MetadataFields({ repo }: { repo?: Repository }) {
  return (
    <>
      <label>
        Display name
        <input
          name="display_name"
          placeholder="Repository name"
          defaultValue={repo?.display_name}
          required={!!repo}
          maxLength={80}
        />
      </label>
      <label>
        Default branch
        <input
          name="default_ref"
          defaultValue={repo?.default_ref ?? ""}
          placeholder="Use source default"
          maxLength={120}
        />
      </label>
    </>
  );
}

export function NewRepository({ user }: Props) {
  const [github, setGithub] = useState(true);
  const navigate = useNavigate();
  const mutation = useMutation({
    mutationFn: (payload: object) =>
      api<Repository>("/repositories", "POST", payload, user),
    onSuccess: (repo) =>
      void navigate("/repositories/" + repo.id, { replace: true }),
  });
  function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    mutation.mutate({
      source_kind: github ? "github" : "local",
      source_locator: fields.get("source_locator"),
      display_name: fields.get("display_name") || undefined,
      default_ref: fields.get("default_ref") || null,
    });
  }
  return (
    <section className="narrow">
      <Back />
      <h1>Add repository</h1>
      <p className="muted">
        Register a source, then choose a branch and start ingestion from its
        repository page.
      </p>
      <form className="panel fields form-body" onSubmit={add}>
        <label>
          Source
          <select
            value={github ? "github" : "local"}
            onChange={(e) => setGithub(e.target.value === "github")}
          >
            <option value="github">Public GitHub</option>
            <option value="local">Local source</option>
          </select>
        </label>
        <label>
          {github ? "GitHub URL" : "Approved source ID"}
          <input
            key={String(github)}
            name="source_locator"
            type={github ? "url" : "text"}
            required
            maxLength={200}
            placeholder={
              github
                ? "https://github.com/owner/repository"
                : "Source ID from your operator"
            }
          />
          <small>
            {github
              ? "Use the public repository URL. Visibility has not been verified."
              : "Local paths are not accepted."}
          </small>
        </label>
        <MetadataFields />
        {mutation.isError && (
          <p role="alert" className="warning">
            {mutation.error instanceof ApiError && mutation.error.status === 409
              ? "Already registered or your repository limit has been reached."
              : mutation.error.message}
          </p>
        )}
        <button className="primary" disabled={mutation.isPending}>
          Register repository
        </button>
      </form>
    </section>
  );
}

export function Details({ user }: Props) {
  const { id } = useParams();
  const path = "/repositories/" + encodeURIComponent(id ?? "");
  const result = useQuery({
    queryKey: ["repository", user.id, path],
    queryFn: () => api<Repository>(path),
  });
  return (
    <>
      <Back />
      {result.isPending ? (
        <p>Loading repository…</p>
      ) : result.isError ? (
        <p role="alert" className="warning">
          {result.error.message}
        </p>
      ) : (
        <RepositoryPage
          key={result.data.id}
          repo={result.data}
          user={user}
          path={path}
        />
      )}
    </>
  );
}

function RepositoryPage({
  user,
  repo,
  path,
}: Props & { repo: Repository; path: string }) {
  const navigate = useNavigate();
  const [confirm, setConfirm] = useState(false);
  const save = useMutation({
    mutationFn: (fields: FormData) =>
      api<Repository>(
        path,
        "PATCH",
        {
          display_name: fields.get("display_name"),
          default_ref: fields.get("default_ref") || null,
        },
        user,
      ),
    onSuccess: (data) =>
      client.setQueryData(["repository", user.id, path], data),
  });
  const archive = useMutation({
    mutationFn: () => api<void>(path, "DELETE", undefined, user),
    onSuccess: () => void navigate("/repositories", { replace: true }),
  });
  return (
    <>
      <div className="repo-title flex items-center gap-3">
        <BookMarked className="accent" size={26} />
        <h1>{repo.display_name}</h1>
        <span className="pill">{repo.role}</span>
      </div>
      <p className="muted source-name">
        {repo.source_kind === "github" ? "GitHub" : "Local"} ·{" "}
        {repo.source_locator}
      </p>
      <div className="work-grid">
        <Sections />
        <div className="work-content">
          <Ingestion user={user} repo={repo} path={path} />
          <div className="repo-grid" id="settings">
            <div className="column">
              <section className="panel">
                <h2>Repository details</h2>
                <div className="form-body">
                  <p className="index-state">
                    <GitBranch size={16} />
                    {repo.indexing_status === "not_indexed"
                      ? "Not indexed"
                      : repo.indexing_status === "ready"
                        ? "Snapshot ready"
                        : repo.indexing_status.replaceAll("_", " ")}
                  </p>
                  {repo.role === "viewer" ? (
                    <p className="muted">
                      Default branch · {repo.default_ref ?? "Source default"}
                    </p>
                  ) : (
                    <form
                      className="fields"
                      key={repo.display_name + repo.default_ref}
                      onChange={() => save.reset()}
                      onSubmit={(e) => {
                        e.preventDefault();
                        save.mutate(new FormData(e.currentTarget));
                      }}
                    >
                      <MetadataFields repo={repo} />
                      {save.isError && (
                        <p role="alert" className="warning">
                          {save.error.message}
                        </p>
                      )}
                      {save.isSuccess && (
                        <p role="status" className="accent">
                          Changes saved
                        </p>
                      )}
                      <button className="primary" disabled={save.isPending}>
                        Save changes
                      </button>
                    </form>
                  )}
                </div>
              </section>
              {repo.role === "owner" && (
                <section className="panel form-body">
                  {confirm ? (
                    <>
                      <p>
                        Archive this repository for all members? It will
                        disappear from the workspace.
                      </p>
                      <div className="actions">
                        <button
                          className="danger"
                          disabled={archive.isPending}
                          onClick={() => archive.mutate()}
                        >
                          Confirm archive
                        </button>
                        <button onClick={() => setConfirm(false)}>
                          Cancel
                        </button>
                      </div>
                    </>
                  ) : (
                    <button className="danger" onClick={() => setConfirm(true)}>
                      <Archive size={16} />
                      Archive repository
                    </button>
                  )}
                  {archive.isError && (
                    <p role="alert">{archive.error.message}</p>
                  )}
                </section>
              )}
            </div>
            {repo.role === "owner" ? (
              <AccessPanel user={user} path={path} />
            ) : (
              <section className="panel">
                <h2>Your access</h2>
                <p className="form-body muted">
                  {repo.role === "viewer"
                    ? "You can view this repository."
                    : "You can update metadata and manage ingestion jobs."}{" "}
                  Only owners can manage membership and archive the repository.
                </p>
              </section>
            )}
          </div>
        </div>
      </div>
      <AccountId user={user} />
    </>
  );
}
