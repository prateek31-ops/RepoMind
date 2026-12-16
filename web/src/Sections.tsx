import { useEffect, useState } from "react";
import {
  Database,
  Braces,
  GitCompareArrows,
  Search,
  MessagesSquare,
  Files,
  Settings,
  ChartColumn,
} from "lucide-react";
import { Link } from "react-router-dom";

const sections = [
  ["snapshots", "Snapshots", Database],
  ["analysis", "Analysis", Braces],
  ["review", "Change review", GitCompareArrows],
  ["code-search", "Code search", Search],
  ["assistant", "Assistant", MessagesSquare],
  ["pinned-source", "Source files", Files],
  ["settings", "Settings", Settings],
] as const;

function jump(id: string) {
  const el = document.getElementById(id);
  if (!el) return;
  el.tabIndex = -1;
  el.focus({ preventScroll: true });
  el.scrollIntoView({ block: "start" });
}
export function Sections() {
  const [available, setAvailable] = useState("");
  const [current, setCurrent] = useState("snapshots");
  useEffect(() => {
    const panel = document.querySelector(".work-content")!;
    const track = () => {
      let active: string = "snapshots";
      for (const [id] of sections) {
        const el = document.getElementById(id);
        if (el && el.getBoundingClientRect().top <= 100) active = id;
      }
      setCurrent(active);
    };
    const sync = () => {
      setAvailable(
        sections
          .filter(([id]) => document.getElementById(id))
          .map(([id]) => id)
          .join(" "),
      );
      track();
    };
    const observer = new MutationObserver(sync);
    observer.observe(panel, { subtree: true, childList: true });
    window.addEventListener("scroll", track, { passive: true });
    sync();
    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", track);
    };
  }, []);
  return (
    <nav className="section-rail" aria-label="Workspace sections">
      <strong>Workspace</strong>
      <select
        aria-label="Jump to section"
        value={current}
        onChange={(e) => jump(e.target.value)}
      >
        {sections.map(([id, title]) => (
          <option key={id} value={id} disabled={!available.includes(id)}>
            {title}
          </option>
        ))}
      </select>
      {sections.map(([id, title, Icon]) => (
        <button
          key={id}
          disabled={!available.includes(id)}
          aria-current={id === current ? "location" : undefined}
          onClick={() => jump(id)}
        >
          <Icon size={17} />
          {title}
        </button>
      ))}
      <Link to="/results">
        <ChartColumn size={17} />
        Saved results
      </Link>
      {!available.includes("assistant") && (
        <small>
          Ingest a snapshot, analyze it and build an index to unlock tools.
          Access depends on your role.
        </small>
      )}
    </nav>
  );
}
