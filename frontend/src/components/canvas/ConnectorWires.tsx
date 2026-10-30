"use client";

import React from "react";
import { NodeConnection } from "./types";

interface NodeRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

interface ConnectorWiresProps {
  connections: NodeConnection[];
  nodeRects: Record<string, NodeRect>;
}

export function ConnectorWires({ connections, nodeRects }: ConnectorWiresProps) {
  return (
    <svg className="absolute inset-0 w-full h-full pointer-events-none z-0 overflow-visible">
      <defs>
        <linearGradient id="activeWireGradient" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#3b82f6" />
          <stop offset="100%" stopColor="#6366f1" />
        </linearGradient>
        <linearGradient id="completedWireGradient" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#10b981" />
          <stop offset="100%" stopColor="#059669" />
        </linearGradient>
        <filter id="wireGlow" x="-20%" y="-20%" width="140%" height="140%">
          <feDropShadow dx="0" dy="1" stdDeviation="3" floodColor="#3b82f6" floodOpacity="0.3" />
        </filter>
      </defs>

      {connections.map((conn, idx) => {
        const fromRect = nodeRects[conn.fromId];
        const toRect = nodeRects[conn.toId];

        if (!fromRect || !toRect) return null;

        const isSameTier = Math.abs(toRect.y - fromRect.y) < 60;
        const isHorizontal = Boolean(conn.isCrossTurn) || (isSameTier && Math.abs(toRect.x - fromRect.x) > 150);
        let x1: number, y1: number, x2: number, y2: number, pathData: string;
        let badgeX = 0;
        let badgeY = 0;

        if (conn.isCrossTurn) {
          // Cross-turn memory route:
          // Exit right port of Outcome node, travel up through empty vertical gutter, enter left port of Prompt node
          x1 = fromRect.x + fromRect.width;
          y1 = fromRect.y + fromRect.height / 2;
          x2 = toRect.x;
          y2 = toRect.y + toRect.height / 2;

          const gx = conn.gutterX ? Math.max(x1 + 30, Math.min(x2 - 30, conn.gutterX)) : Math.round((x1 + x2) / 2);
          const r = 24;

          if (y1 > y2 + 2 * r) {
            // Elegant rounded conduit through the empty vertical gutter channel
            pathData =
              `M ${x1} ${y1} ` +
              `L ${gx - r} ${y1} ` +
              `Q ${gx} ${y1}, ${gx} ${y1 - r} ` +
              `L ${gx} ${y2 + r} ` +
              `Q ${gx} ${y2}, ${gx + r} ${y2} ` +
              `L ${x2} ${y2}`;
          } else {
            const dx = Math.max(70, Math.abs(x2 - x1) * 0.45);
            pathData = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
          }

          badgeX = gx;
          badgeY = y2 + 36;
        } else if (isHorizontal) {
          // Horizontal S-curve from Right edge of Source to Left edge of Target
          x1 = fromRect.x + fromRect.width;
          y1 = fromRect.y + fromRect.height / 2;
          x2 = toRect.x;
          y2 = toRect.y + toRect.height / 2;

          const dx = Math.max(70, Math.abs(x2 - x1) * 0.45);
          pathData = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
          badgeX = (x1 + x2) / 2;
          badgeY = (y1 + y2) / 2;
        } else {
          // Vertical flow from Bottom of Source to Top of Target
          x1 = fromRect.x + fromRect.width / 2;
          y1 = fromRect.y + fromRect.height;
          x2 = toRect.x + toRect.width / 2;
          y2 = toRect.y;

          const dy = Math.max(40, Math.abs(y2 - y1) * 0.5);
          pathData = `M ${x1} ${y1} C ${x1} ${y1 + dy}, ${x2} ${y2 - dy}, ${x2} ${y2}`;
          badgeX = (x1 + x2) / 2;
          badgeY = (y1 + y2) / 2;
        }

        let strokeColor = "#cbd5e1"; // default pending wire
        let strokeWidth = 2;
        let isAnimated = false;
        let filter = "";

        if (conn.isActive) {
          strokeColor = "url(#activeWireGradient)";
          strokeWidth = 3;
          isAnimated = true;
          filter = "url(#wireGlow)";
        } else if (conn.isCompleted) {
          strokeColor = conn.isCrossTurn ? "#8b5cf6" : isHorizontal ? "#6366f1" : "#10b981";
          strokeWidth = 2.5;
        }

        return (
          <g key={`${conn.fromId}->${conn.toId}-${idx}`}>
            {/* Background halo for crisp contrast over dot grid */}
            <path
              d={pathData}
              fill="none"
              stroke="#ffffff"
              strokeWidth={strokeWidth + 3}
              strokeLinecap="round"
            />

            {/* Main connecting wire */}
            <path
              d={pathData}
              fill="none"
              stroke={strokeColor}
              strokeWidth={strokeWidth}
              strokeDasharray={isAnimated ? "8 6" : undefined}
              className={isAnimated ? "animate-wire-flow" : undefined}
              filter={filter}
              strokeLinecap="round"
            />

            {/* Optional Wire Badge Label (e.g. Next Turn Memory) */}
            {conn.label && (
              <g transform={`translate(${badgeX}, ${badgeY})`}>
                <rect
                  x="-58"
                  y="-12"
                  width="116"
                  height="24"
                  rx="12"
                  fill="#ffffff"
                  stroke={conn.isCrossTurn ? "#8b5cf6" : isHorizontal ? "#6366f1" : "#10b981"}
                  strokeWidth="1.5"
                  className="shadow-sm"
                />
                <text
                  x="0"
                  y="4"
                  textAnchor="middle"
                  fill={conn.isCrossTurn ? "#7c3aed" : isHorizontal ? "#4f46e5" : "#047857"}
                  fontSize="9.5"
                  fontWeight="600"
                  fontFamily="monospace"
                >
                  {conn.label}
                </text>
              </g>
            )}

            {/* Port Dots */}
            <circle cx={x1} cy={y1} r="3.5" fill="#ffffff" stroke={strokeColor} strokeWidth="2" />
            <circle cx={x2} cy={y2} r="3.5" fill="#ffffff" stroke={strokeColor} strokeWidth="2" />
          </g>
        );
      })}
    </svg>
  );
}
