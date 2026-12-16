import report from "./results.json";
import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
const names: Record<string, string> = {
  keyword: "BM25",
  vector: "Vector",
  hybrid: "Hybrid",
  dependency_hybrid: "Hybrid + graph",
};
const seconds = (ms: number) => (ms / 1000).toFixed(2) + " s";
export function Results() {
  const { search, questions, costs, agents, changes } = report;
  return (
    <div className="report">
      <Link to="/repositories" className="back">
        <ArrowLeft size={16} />
        Repositories
      </Link>
      <h1>Evaluation results</h1>
      <p className="muted">
        Saved local measurements across public and synthetic repositories. Each
        study uses its own workload.
      </p>
      <div className="studies">
        <section className="study ranking">
          <h2>Retrieval quality</h2>
          <p>
            {questions} questions · 68 synthetic and 16 on ItsDangerous. Recall
            and reciprocal rank use {search.keyword.answerable} answerable
            questions.
          </p>
          <div className="score-row labels">
            <span>Mode</span>
            <span>Recall @ 10</span>
            <span>MRR</span>
            <span>p50 / p95</span>
          </div>
          {Object.entries(search).map(([mode, s]) => (
            <div key={mode} className="score-row">
              <strong>{names[mode]}</strong>
              <div className="track">
                <i style={{ width: s.recall10 * 100 + "%" }} />
                {(100 * s.recall10).toFixed(1)}%
              </div>
              <span>{s.mrr.toFixed(3)}</span>
              <span>
                {s.p50.toFixed(1)} / {s.p95.toFixed(1)} ms
              </span>
            </div>
          ))}
          <p>
            Vector retrieval ranked highest here. All three dense modes returned
            candidates on all seven absent questions. BM25 returned none on
            five.
          </p>
        </section>
        <section className="study">
          <h2>Incremental work</h2>
          <p>
            Worker time across two paired synthetic trials, excluding queue
            time.
          </p>
          {costs.map((cost, i) => (
            <div className="measure" key={i}>
              <strong>
                {i ? "Embedding · 1,200 chunks" : "Ingestion · 1,000 files"}
              </strong>
              {(["full", "incremental"] as const).map((k) => (
                <div key={k}>
                  <span>{k}</span>
                  {cost[k].map(seconds).join(" / ")}
                </div>
              ))}
              <small>
                {i
                  ? "1,160 vectors reused after edits to 40 files"
                  : "950 files reused after 50 edits"}
              </small>
            </div>
          ))}
        </section>
        <section className="study">
          <h2>Assistant efficiency</h2>
          <p>Same 32 synthetic prompts per run · local Qwen 0.5B</p>
          {agents.map((a, i) => (
            <div key={i} className="measure">
              <strong>
                {i ? "Revised agent" : "Earlier agent"} · {a.tools} tool calls
              </strong>
              <div>
                <span>p50 / p95</span>
                {seconds(a.latency.p50)} / {seconds(a.latency.p95)}
              </div>
            </div>
          ))}
          <p>
            AI review credited 5 → 17 of 26 answerable cases. No independent
            human grading. The revised agent abstained on all six absent and
            five answerable questions. All 30 citations resolved. Valid
            locations alone cannot establish accuracy.
          </p>
        </section>
        <section className="study">
          <h2>Change review</h2>
          <p>
            14 authored patches across two synthetic projects. Static checks
            only.
          </p>
          {(
            [
              ["Impact", changes.impact],
              ["Findings", changes.findings],
            ] as const
          ).map(([label, d]) => (
            <div className="measure" key={label}>
              <strong>
                {label} · {d.hits}/{d.expected} labels
              </strong>
              <div>
                <span>Precision / recall</span>
                {100 * d.precision}% / {100 * d.recall}%
              </div>
            </div>
          ))}
          <p>
            {changes.valid}/{changes.citations} valid references ·{" "}
            {changes.false_positives} findings on {changes.harmless} harmless
            edits. HTTP p50 / p95 {changes.p50_ms} / {changes.p95_ms} ms. Real
            defect detection remains unmeasured.
          </p>
        </section>
      </div>
    </div>
  );
}
