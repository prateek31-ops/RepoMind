import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { ArrowUpRight, Activity, Monitor } from "lucide-react";
import { StatusPage } from "./StatusPage";
import "@fontsource-variable/inter";
import "./style.css";

const client = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchInterval: 30000, staleTime: 5000 },
  },
});

function App() {
  return (
    <>
      <header>
        <div className="wrap flex items-center gap-6">
          <Link className="brand flex items-center gap-2.5" to="/">
            <img width="31" height="31" src="/mark.svg" alt="" />
            RepoMind
          </Link>
          <nav className="flex items-stretch gap-6" aria-label="Main">
            <Link to="/">
              <Activity size={16} />
              Status
            </Link>
            <a href="/docs" target="_blank" rel="noreferrer">
              API docs <ArrowUpRight size={15} />
            </a>
          </nav>
          <span className="environment ml-auto items-center gap-2">
            <Monitor size={15} /> Local
          </span>
        </div>
      </header>
      <main className="wrap">
        <Routes>
          <Route path="/" element={<StatusPage />} />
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
