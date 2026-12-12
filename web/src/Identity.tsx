import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Check, Copy, Eye, EyeOff, LogOut } from "lucide-react";
import { api, ApiError, switchSession, type Account } from "./client";

export function AuthPage({ register = false }: { register?: boolean }) {
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [accepted, setAccepted] = useState(false);
  const [visible, setVisible] = useState(false);
  const navigate = useNavigate();
  const signup = register && !accepted;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    setPending(true);
    setError("");
    try {
      if (signup) {
        await api("/users", "POST", data);
        setAccepted(true);
        setVisible(false);
        const input = form.elements.namedItem("password");
        if (input instanceof HTMLInputElement) {
          input.value = "";
          input.focus();
        }
      } else {
        const user = await api<Account>("/sessions", "POST", data);
        switchSession(user);
        void navigate("/repositories", { replace: true });
      }
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 401
          ? "Email or password is incorrect."
          : e instanceof ApiError && e.status === 422
            ? "Enter a valid email and a passphrase that meets the requirements."
            : (e as Error).message,
      );
    } finally {
      setPending(false);
    }
  }
  return (
    <section className="auth-layout">
      <div className="auth-art" aria-hidden="true">
        <img src="/stack.svg" alt="" />
      </div>
      <form className="auth-form fields" onSubmit={(e) => void submit(e)}>
        <div>
          <h1>{signup ? "Create an account" : "Sign in"}</h1>
          <p className="muted">
            {signup
              ? "Use an email address to identify your local account."
              : "Access your RepoMind repositories."}
          </p>
        </div>
        {accepted && (
          <p className="notice" role="status">
            Registration submitted. Sign in with your credentials to continue.
          </p>
        )}
        <label>
          Email address
          <input
            type="email"
            name="email"
            autoComplete="email"
            required
            maxLength={254}
            placeholder="you@example.com"
          />
        </label>
        <div>
          <label htmlFor="password">Password</label>
          <div className="password">
            <input
              id="password"
              type={visible ? "text" : "password"}
              autoComplete={signup ? "new-password" : "current-password"}
              name="password"
              required
              minLength={signup ? 15 : 1}
              maxLength={128}
              aria-describedby={signup ? "password-help" : undefined}
            />
            <button
              type="button"
              className="icon"
              aria-label={visible ? "Hide password" : "Show password"}
              onClick={() => setVisible(!visible)}
            >
              {visible ? <EyeOff size={17} /> : <Eye size={17} />}
            </button>
          </div>
          {signup && (
            <small id="password-help">
              Use 15–128 characters with at least four distinct characters.
            </small>
          )}
        </div>
        {error && (
          <p className="warning" role="alert">
            {error}
          </p>
        )}
        <button disabled={pending} className="primary">
          {pending ? "Please wait…" : signup ? "Create account" : "Sign in"}
          <ArrowRight size={16} />
        </button>
        <p className="muted">
          {signup ? "Already registered? " : "New to RepoMind? "}
          <Link
            className="accent"
            to={signup ? "/login" : "/register"}
            onClick={() => {
              setAccepted(false);
              setError("");
            }}
          >
            {signup ? "Sign in" : "Create account"}
          </Link>
        </p>
      </form>
    </section>
  );
}

export function AccountId({ user }: { user: Account }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="account-id">
      <span>Your account ID</span>
      <code>{user.id}</code>
      <button
        type="button"
        aria-label="Copy account ID"
        onClick={() =>
          void navigator.clipboard
            .writeText(user.id)
            .then(() => {
              setCopied(true);
              setTimeout(() => setCopied(false), 2000);
            })
            .catch(() => setCopied(false))
        }
      >
        {copied ? <Check size={15} /> : <Copy size={15} />}
      </button>
    </div>
  );
}

export function Logout({ user }: { user: Account }) {
  const navigate = useNavigate();
  const [error, setError] = useState("");
  async function logout() {
    try {
      await api("/sessions/current", "DELETE", undefined, user);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) {
        setError("Sign out failed. Try again.");
        return;
      }
    }
    switchSession(null);
    void navigate("/login", { replace: true });
  }
  return (
    <div className="signout">
      <button
        type="button"
        onClick={() => void logout()}
        title={user.email}
        aria-label="Sign out"
      >
        <LogOut size={16} />
        <span>Sign out</span>
      </button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
