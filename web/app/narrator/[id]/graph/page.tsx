"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  ReactFlow,
  Background,
  Controls,
  type Node,
  type Edge,
  useNodesState,
  useEdgesState,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

interface GraphData {
  nodes: { id: number; name: string; tabaqah: number | null; death: number | null; center: boolean }[];
  edges: { source: number; target: number; weight: number }[];
}

export default function NarratorGraph() {
  const params = useParams();
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(`/api/narrators/${params.id}/graph`)
      .then((r) => r.json())
      .then((data: GraphData) => {
        setGraphData(data);

        // Layout: center node in middle, others in a circle
        const centerNode = data.nodes.find((n) => n.center);
        const others = data.nodes.filter((n) => !n.center);
        const cx = 400, cy = 300, radius = 300;

        const flowNodes: Node[] = data.nodes.map((n, i) => {
          let x: number, y: number;
          if (n.center) {
            x = cx;
            y = cy;
          } else {
            const idx = others.indexOf(n);
            const angle = (2 * Math.PI * idx) / others.length;
            x = cx + radius * Math.cos(angle);
            y = cy + radius * Math.sin(angle);
          }

          return {
            id: String(n.id),
            position: { x, y },
            data: { label: n.name },
            style: {
              background: n.center ? "#d97706" : "#262626",
              color: n.center ? "#000" : "#e5e5e5",
              border: `2px solid ${n.center ? "#f59e0b" : "#525252"}`,
              borderRadius: "8px",
              padding: "8px 12px",
              fontSize: n.center ? "14px" : "12px",
              fontFamily: "var(--font-arabic)",
              width: "auto",
              minWidth: "100px",
              textAlign: "center" as const,
            },
          };
        });

        const maxWeight = Math.max(...data.edges.map((e) => e.weight), 1);
        const flowEdges: Edge[] = data.edges.map((e, i) => ({
          id: `e${i}`,
          source: String(e.source),
          target: String(e.target),
          style: {
            stroke: "#525252",
            strokeWidth: Math.max(1, (e.weight / maxWeight) * 4),
          },
          label: String(e.weight),
          labelStyle: { fill: "#737373", fontSize: 10, fontFamily: "var(--font-geist)" },
          labelBgStyle: { fill: "#171717" },
        }));

        setNodes(flowNodes);
        setEdges(flowEdges);
        setLoading(false);
      });
  }, [params.id]);

  if (loading) return <div className="text-center py-12 text-neutral-500">Loading graph...</div>;

  const centerName = graphData?.nodes.find((n) => n.center)?.name || "";

  return (
    <div>
      <div className="flex items-center gap-4 mb-4">
        <Link href={`/narrator/${params.id}`} className="text-neutral-500 hover:text-neutral-300 text-sm font-[family-name:var(--font-geist)]">
          &larr; Back to narrator
        </Link>
        <h1 className="text-xl font-bold">
          شبكة <span className="text-amber-500">{centerName}</span>
        </h1>
      </div>

      <div className="bg-neutral-900 rounded-xl border border-neutral-800 overflow-hidden" style={{ height: "70vh" }}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          fitView
          colorMode="dark"
          onNodeClick={(_, node) => {
            if (node.id !== String(params.id)) {
              window.location.href = `/narrator/${node.id}/graph`;
            }
          }}
        >
          <Background color="#333" gap={20} />
          <Controls />
        </ReactFlow>
      </div>

      <p className="mt-2 text-neutral-600 text-xs font-[family-name:var(--font-geist)]">
        Click a node to explore that narrator&apos;s network. Edge labels show shared hadith count.
      </p>
    </div>
  );
}
