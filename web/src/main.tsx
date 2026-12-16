import { StrictMode, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import {
  BrowserRouter,
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
} from "react-router-dom";
import { Activity, ArrowUpRight, BookMarked } from "lucide-react";
import { StatusPage } from "./StatusPage";
import { AuthPage, Logout } from "./Identity";
import { client, me, switchSession } from "./client";
import { Dashboard, Details, NewRepository } from "./Workspace";
import "@fontsource-variable/inter";
import "./style.css";
import "./workspace.css";
import "./polish.css";
import { Results } from "./Results";

function App() {
  const session = useQuery({
    queryKey: ["me"],
    queryFn: me,
    refetchOnWindowFocus: "always",
  });
  const user = session.isError ? null : session.data;
  useEffect(() => {
    if (!user) return;
    const timer = setTimeout(
      () => switchSession(null, false),
      Math.max(0, Date.parse(user.expires_at) - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [user]);
  const gate = session.isPending ? (
    <p className="notice">Checking session…</p>
  ) : session.isError ? (
    <p role="alert" className="notice">
      Could not check your session.{" "}
      <button onClick={() => void session.refetch()}>Retry</button>
    </p>
  ) : (
    <Navigate to="/login" replace />
  );
  return (
    <>
      <header>
        <div className="wrap flex items-center gap-6">
          <Link
            className="brand flex items-center gap-2.5"
            to={user ? "/repositories" : "/"}
          >
            <img width="31" height="31" src="/mark.svg" alt="" />
            RepoMind
          </Link>
          <nav className="flex items-stretch gap-6" aria-label="Main">
            <NavLink to="/" end>
              <Activity size={16} />
              Status
            </NavLink>
            <NavLink to="/repositories">
              <BookMarked size={16} />
              Repositories
            </NavLink>
            <NavLink to="/results">Results</NavLink>
            <a href="/docs" target="_blank" rel="noreferrer">
              API docs <ArrowUpRight size={15} />
            </a>
          </nav>
          <div className="ml-auto">
            {user ? (
              <Logout user={user} />
            ) : (
              <Link to="/login" className="nav-login">
                Sign in
              </Link>
            )}
          </div>
        </div>
      </header>
      <main className="wrap">
        <Routes>
          <Route path="/results" element={<Results />} />
          <Route path="/" element={<StatusPage />} />
          <Route
            path="/login"
            element={
              user ? (
                <Navigate to="/repositories" replace />
              ) : (
                <AuthPage key="login" />
              )
            }
          />
          <Route
            path="/register"
            element={
              user ? (
                <Navigate to="/repositories" replace />
              ) : (
                <AuthPage key="register" register />
              )
            }
          />
          <Route
            path="/repositories"
            element={user ? <Dashboard key={user.id} user={user} /> : gate}
          />
          <Route
            path="/repositories/new"
            element={user ? <NewRepository user={user} /> : gate}
          />
          <Route
            path="/repositories/:id"
            element={user ? <Details user={user} /> : gate}
          />
          <Route
            path="*"
            element={
              <section>
                <h1>Page not found</h1>
                <Link to="/" className="accent">
                  Return to status
                </Link>
              </section>
            }
          />
        </Routes>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
