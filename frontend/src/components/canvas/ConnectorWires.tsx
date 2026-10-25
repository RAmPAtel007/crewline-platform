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
        <linearGradient id="activeWireGradient" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#3b82f6" />
          <stop offset="100%" stopColor="#6366f1" />
        </linearGradient>
        <linearGradient id="completedWireGradient" x1="0%" y1="0%" x2="0%" y2="100%">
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

        // Port anchors: Bottom of source node -> Top of target node
        const x1 = fromRect.x + fromRect.width / 2;
        const y1 = fromRect.y + fromRect.height;
        const x2 = toRect.x + toRect.width / 2;
        const y2 = toRect.y;

        const dy = Math.max(40, Math.abs(y2 - y1) * 0.5);
        const pathData = `M ${x1} ${y1} C ${x1} ${y1 + dy}, ${x2} ${y2 - dy}, ${x2} ${y2}`;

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
          strokeColor = "#10b981";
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

            {/* Port Dots */}
            <circle cx={x1} cy={y1} r="3.5" fill="#ffffff" stroke={strokeColor} strokeWidth="2" />
            <circle cx={x2} cy={y2} r="3.5" fill="#ffffff" stroke={strokeColor} strokeWidth="2" />
          </g>
        );
      })}
    </svg>
  );
}
