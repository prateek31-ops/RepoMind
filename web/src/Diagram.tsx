import { useId } from "react";
import type { Graph } from "./Intelligence";

export function Diagram({
  data,
  focus,
  select,
}: {
  data: Graph;
  focus: string;
  select: (id: string) => void;
}) {
  const marker = useId();
  // Lay out by undirected distance so no connector crosses an intermediate column.
  const layers: string[][] = [[focus]];
  const visited = new Set([focus]);
  for (const layer of layers) {
    const next: string[] = [];
    for (const { source, target } of data.edges) {
      if (!target) continue;
      const other = layer.includes(source)
        ? target
        : layer.includes(target)
          ? source
          : null;
      if (other && !visited.has(other)) {
        visited.add(other);
        next.push(other);
      }
    }
    if (next.length) layers.push(next);
  }
  const height = 24 + Math.max(...layers.map((l) => l.length)) * 84;
  const positions = layers.flatMap((layer, level) =>
    layer.map((id, row) => ({
      ...data.nodes.find((n) => n.id === id)!,
      x: 120 + level * 270,
      y: height / 2 + (row - (layer.length - 1) / 2) * 84,
    })),
  );
  return (
    <div className="graph-scroll" role="group" aria-label="Dependency graph">
      <div className="diagram" style={{ height, width: layers.length * 270 }}>
        <svg width="100%" height={height} aria-hidden="true">
          <defs>
            <marker
              id={marker}
              markerWidth="8"
              markerHeight="8"
              refX="7"
              refY="4"
              orient="auto"
            >
              <path d="M0 0L8 4L0 8Z" fill="#9aaea0" />
            </marker>
          </defs>
          {data.edges.map((e, i) => {
            const a = positions.find((p) => p.id === e.source),
              b = positions.find((p) => p.id === e.target);
            if (!a || !b) return null;
            const sign = a.x < b.x ? 1 : -1;
            const lane = sign * (e.resolution === "heuristic" ? 12 : 5);
            const d =
              a === b
                ? `M${a.x - 65} ${a.y - 23} q65 -36 130 0`
                : a.x === b.x
                  ? `M${a.x + 90} ${a.y} q62 ${(b.y - a.y) / 2} 0 ${b.y - a.y}`
                  : `M${a.x + sign * 90} ${a.y + lane} C${a.x + sign * 137} ${a.y + lane + sign * 6} ${b.x - sign * 137} ${b.y + lane + sign * 6} ${b.x - sign * 90} ${b.y + lane}`;
            return (
              <path
                key={i}
                d={d}
                fill="none"
                stroke="#9aaea0"
                strokeWidth="1.5"
                strokeDasharray={
                  e.resolution === "heuristic" ? "4 4" : undefined
                }
                markerEnd={`url(#${marker})`}
              />
            );
          })}
        </svg>
        {positions.map((n) => (
          <button
            key={n.id}
            style={{ left: n.x - 90, top: n.y - 23 }}
            aria-pressed={n.id === focus}
            title={n.path}
            onClick={() => select(n.id)}
          >
            {n.name ?? n.path.split("/").at(-1)}
            <small>
              {n.kind}
              {n.component ? " · ↻ Cycle " + n.component : ""}
            </small>
          </button>
        ))}
      </div>
    </div>
  );
}
