import { useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, ApiError, client, type Account, type Role } from "./client";

interface Member {
  user_id: string;
  role: Role;
}
interface Key {
  id: string;
  user_id: string;
  expires_at: string;
}

function Roles() {
  return (
    <>
      <option value="viewer">Viewer</option>
      <option value="maintainer">Maintainer</option>
      <option value="owner">Owner</option>
    </>
  );
}

export function AccessPanel({ user, path }: { user: Account; path: string }) {
  const members = path + "/members";
  const credentials = path + "/credentials";
  const roster = useQuery({
    queryKey: ["repository", user.id, members],
    queryFn: () => api<Member[]>(members),
  });
  const keys = useQuery({
    queryKey: ["repository", user.id, credentials],
    queryFn: () => api<Key[]>(credentials),
  });
  const [secret, setSecret] = useState("");
  const grantForm = useRef<HTMLFormElement>(null);
  const refresh = () =>
    client.invalidateQueries({ queryKey: ["repository", user.id] });
  const edit = useMutation({
    mutationFn: ({ id, role }: { id: string; role?: string }) =>
      api<void>(
        members + "/" + encodeURIComponent(id),
        role ? "PUT" : "DELETE",
        role ? { role } : undefined,
        user,
      ),
    onSuccess: () => {
      grantForm.current?.reset();
      return refresh();
    },
  });
  const credential = useMutation({
    mutationFn: async (id: string) => {
      if (id) {
        await api<void>(credentials + "/" + id, "DELETE", undefined, user);
        setSecret("");
      } else {
        const issued = await api<{ token: string }>(
          credentials,
          "POST",
          {},
          user,
        );
        setSecret(issued.token);
      }
    },
    onSuccess: refresh,
  });

  function change(id: string, role?: string) {
    if (
      (role === "owner" || !role || id === user.id) &&
      !window.confirm(
        `Confirm ${role ? "role change to " + role : "removal"} for ${id}?`,
      )
    )
      return;
    edit.mutate({ id, role });
  }

  return (
    <div className="column">
      <section className="panel">
        <h2>Members</h2>
        <div className="form-body">
          <p className="muted">
            Ask your teammate for their account ID. Confirm it with them before
            granting access.
          </p>
          <form
            ref={grantForm}
            className="grant"
            onSubmit={(event) => {
              event.preventDefault();
              const fields = new FormData(event.currentTarget);
              change(
                String(fields.get("id")).trim(),
                String(fields.get("role")),
              );
            }}
          >
            <input
              name="id"
              aria-label="Account ID"
              placeholder="Account ID"
              required
              maxLength={36}
              minLength={36}
              pattern="[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
            />
            <select aria-label="New member role" name="role">
              <Roles />
            </select>
            <button className="primary" disabled={edit.isPending}>
              Grant access
            </button>
          </form>
          {edit.isError && (
            <p role="alert" className="warning">
              {edit.error instanceof ApiError && edit.error.status === 409
                ? "Keep at least one owner and no more than 100 members."
                : edit.error.message}
            </p>
          )}
          {roster.isPending ? (
            <p>Loading members…</p>
          ) : roster.isError ? (
            <p role="alert">{roster.error.message}</p>
          ) : (
            roster.data.map((member) => (
              <div className="member" key={member.user_id}>
                <code>
                  {member.user_id === user.id ? "You" : member.user_id}
                </code>
                <select
                  aria-label={"Role for " + member.user_id}
                  value={member.role}
                  disabled={edit.isPending}
                  onChange={(e) => change(member.user_id, e.target.value)}
                >
                  <Roles />
                </select>
                <button
                  className="remove"
                  disabled={edit.isPending}
                  onClick={() => change(member.user_id)}
                >
                  Remove
                </button>
              </div>
            ))
          )}
        </div>
      </section>
      <details className="panel keys">
        <summary>Read-only credentials</summary>
        <div className="form-body">
          <p className="muted">
            Each token can read only this repository’s metadata for 24 hours.
          </p>
          {secret ? (
            <div className="notice">
              <p>Save this token now. It is shown only once.</p>
              <code>{secret}</code>
              <button onClick={() => setSecret("")}>Dismiss</button>
            </div>
          ) : (
            <button
              className="refresh"
              disabled={credential.isPending}
              onClick={() => credential.mutate("")}
            >
              Issue token
            </button>
          )}
          {credential.isError && <p role="alert">{credential.error.message}</p>}
          {keys.isError ? (
            <p role="alert">{keys.error.message}</p>
          ) : (
            keys.data?.map((key) => (
              <div className="member" key={key.id}>
                <code>{key.id.slice(0, 8)}</code>
                <small>
                  Expires {new Date(key.expires_at).toLocaleString()}
                </small>
                <button
                  className="remove"
                  disabled={credential.isPending}
                  onClick={() => credential.mutate(key.id)}
                >
                  Revoke
                </button>
              </div>
            ))
          )}
        </div>
      </details>
    </div>
  );
}
