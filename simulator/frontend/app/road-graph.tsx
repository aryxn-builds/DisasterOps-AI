"use client";

import { useEffect, useRef } from "react";
import { prettyId, type Road, type Scenario, type TraceEvent } from "./model";

function roadOffsets(edges: Road[]) {
  const corridors = new Map<string, Road[]>();
  for (const edge of edges) {
    const key = [edge.from_node, edge.to_node].sort().join("/");
    const roads = corridors.get(key);
    if (roads) roads.push(edge);
    else corridors.set(key, [edge]);
  }

  const offsets = new Map<string, number>();
  for (const corridor of corridors.values()) {
    corridor.sort((left, right) => left.id.localeCompare(right.id));
    const spread = (corridor.length - 1) / 2;
    const spacing = Math.min(8, 22 / Math.max(1, spread));
    corridor.forEach((edge, index) => {
      const direction = edge.from_node < edge.to_node ? 1 : -1;
      offsets.set(edge.id, direction * (index - spread) * spacing);
    });
  }
  return offsets;
}

export function closedAt(events: TraceEvent[], minute: number): Set<string> {
  const closed = new Set<string>();
  for (const { minute: when, details } of events) {
    if (when > minute) break;
    const change = details.event;
    if (change?.type === "road_status") {
      if (change.closed) closed.add(change.edge_id);
      else closed.delete(change.edge_id);
    }
  }
  return closed;
}

export function RoadGraph({
  scenario,
  closed,
  approach,
  onward,
  selectedNode,
}: {
  scenario: Scenario;
  closed?: Set<string>;
  approach?: string[];
  onward?: string[];
  selectedNode?: string;
}) {
  const target = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = target.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const offsets = roadOffsets(scenario.edges);
    const draw = () => {
      const { width, height } = canvas.getBoundingClientRect();
      if (!width || !height) return;
      const ratio = window.devicePixelRatio || 1;
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
      ctx.scale(ratio, ratio);
      ctx.fillStyle = "#dfe5ec";
      for (let x = 12; x < width; x += 18)
        for (let y = 12; y < height; y += 18) {
          ctx.fillRect(x, y, 1.1, 1.1);
        }
      const xs = scenario.nodes.map((node) => node.x),
        ys = scenario.nodes.map((node) => node.y);
      const xStart = Math.min(...xs),
        yStart = Math.min(...ys);
      const xSpan = Math.max(...xs) - xStart,
        ySpan = Math.max(...ys) - yStart;
      const scale = Math.min(
        (width - 72) / Math.max(xSpan, 1),
        (height - 72) / Math.max(ySpan, 1),
      );
      const points = new Map(
        scenario.nodes.map((node) => [
          node.id,
          {
            x: (width - xSpan * scale) / 2 + (node.x - xStart) * scale,
            y: (height - ySpan * scale) / 2 + (node.y - yStart) * scale,
          },
        ]),
      );
      const marks = new Map([
        ...(approach ?? []).map((id) => [id, "#2563eb"] as const),
        ...(onward ?? []).map((id) => [id, "#0f766e"] as const),
      ]);
      const edges = [...scenario.edges].sort(
        (a, b) =>
          Number(!!marks.get(a.id) || !!closed?.has(a.id)) -
          Number(!!marks.get(b.id) || !!closed?.has(b.id)),
      );
      for (const edge of edges) {
        const start = points.get(edge.from_node),
          end = points.get(edge.to_node);
        if (!start || !end) continue;
        const length = Math.hypot(end.x - start.x, end.y - start.y);
        if (length < 18) continue;
        const dx = (end.x - start.x) / length,
          dy = (end.y - start.y) / length;
        const gap = offsets.get(edge.id) ?? 0;
        const color = closed?.has(edge.id)
          ? "#303744"
          : (marks.get(edge.id) ?? "#a3afbd");
        const x1 = start.x + dx * 9 - dy * gap,
          y1 = start.y + dy * 9 + dx * gap;
        const x2 = end.x - dx * 11 - dy * gap,
          y2 = end.y - dy * 11 + dx * gap;
        ctx.strokeStyle = color;
        ctx.lineWidth = marks.has(edge.id) || closed?.has(edge.id) ? 2.5 : 1.15;
        ctx.setLineDash(closed?.has(edge.id) ? [4, 4] : []);
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
        ctx.setLineDash([]);
        if (length > 32) {
          ctx.beginPath();
          ctx.moveTo(x2 - dx * 5 - dy * 2.8, y2 - dy * 5 + dx * 2.8);
          ctx.lineTo(x2, y2);
          ctx.lineTo(x2 - dx * 5 + dy * 2.8, y2 - dy * 5 - dx * 2.8);
          ctx.stroke();
        }
        if (closed?.has(edge.id)) {
          const midX = (x1 + x2) / 2,
            midY = (y1 + y2) / 2;
          ctx.beginPath();
          ctx.moveTo(midX - 4, midY - 4);
          ctx.lineTo(midX + 4, midY + 4);
          ctx.moveTo(midX + 4, midY - 4);
          ctx.lineTo(midX - 4, midY + 4);
          ctx.stroke();
        }
      }
      const facilities = new Set(
        scenario.facilities.map((item) => item.node_id),
      );
      ctx.font = "600 11px system-ui";
      ctx.textAlign = "center";
      for (const [id, point] of points) {
        const selected = id === selectedNode;
        ctx.fillStyle = selected ? "#2563eb" : "#ffffff";
        ctx.strokeStyle = selected ? "#2563eb" : "#252b35";
        ctx.lineWidth = 1.7;
        ctx.beginPath();
        if (facilities.has(id)) ctx.rect(point.x - 5, point.y - 5, 10, 10);
        else ctx.arc(point.x, point.y, selected ? 6 : 4.8, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        const label = prettyId(id);
        const labelX = Math.max(34, Math.min(width - 34, point.x));
        ctx.lineWidth = 3;
        ctx.strokeStyle = "#f9fafc";
        ctx.strokeText(label, labelX, point.y + 21, 78);
        ctx.fillStyle = "#262d38";
        ctx.fillText(label, labelX, point.y + 21, 78);
      }
    };
    const observer = new ResizeObserver(draw);
    observer.observe(canvas);
    draw();
    return () => observer.disconnect();
  }, [scenario, closed, approach, onward, selectedNode]);

  return (
    <figure className="map">
      <canvas
        className="mapCanvas"
        ref={target}
        role="img"
        aria-label={`Synthetic directed road graph with ${scenario.nodes.length} nodes, ${scenario.edges.length} roads and ${closed?.size ?? 0} closed roads.`}
      />
      <figcaption className="mapLegend">
        <span>
          <i className="line open" />
          Open road
        </span>
        <span>
          <i className="line closure" />
          Closed road
        </span>
        <span>
          <i className="line path" />
          Approach
        </span>
        <span>
          <i className="line onward" />
          Onward
        </span>
        <span className="facilityLegend">
          <i className="facilityPoint" />
          Facility
        </span>
      </figcaption>
      {!!closed?.size && (
        <p className="closedNote">
          Closed roads · {[...closed].map(prettyId).join(", ")}
        </p>
      )}
    </figure>
  );
}
