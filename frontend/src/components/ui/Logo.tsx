import React from "react";
import Link from "next/link";
import { Sparkles } from "lucide-react";

interface LogoProps {
  href?: string;
  size?: "sm" | "md" | "lg";
  showWordmark?: boolean;
  badge?: string;
  className?: string;
}

const SIZES = {
  sm: { tile: "h-8 w-8 rounded-xl", icon: "h-4 w-4", text: "text-base" },
  md: { tile: "h-9 w-9 rounded-xl", icon: "h-[18px] w-[18px]", text: "text-lg" },
  lg: { tile: "h-11 w-11 rounded-2xl", icon: "h-5 w-5", text: "text-2xl" },
};

export function LogoMark({ size = "md", className = "" }: { size?: LogoProps["size"]; className?: string }) {
  const s = SIZES[size];
  return (
    <span
      className={`relative inline-flex shrink-0 items-center justify-center bg-gradient-to-br from-sky-400 via-indigo-500 to-fuchsia-500 text-white shadow-lg shadow-indigo-500/30 ${s.tile} ${className}`}
    >
      <span className="absolute inset-[1px] rounded-[inherit] bg-gradient-to-br from-indigo-500 to-violet-600" />
      <Sparkles className={`relative ${s.icon}`} />
    </span>
  );
}

export function Logo({ href = "/", size = "md", showWordmark = true, badge, className = "" }: LogoProps) {
  const s = SIZES[size];
  return (
    <Link href={href} className={`group inline-flex items-center gap-2.5 ${className}`} aria-label="Crewline home">
      <LogoMark size={size} className="transition-transform duration-300 ease-out-expo group-hover:rotate-6 group-hover:scale-105" />
      {showWordmark && (
        <span className={`font-display font-extrabold tracking-tight text-white ${s.text}`}>Crewline</span>
      )}
      {badge && (
        <span className="hidden rounded-full border border-indigo-400/25 bg-indigo-500/10 px-2 py-0.5 font-mono text-[10px] font-medium text-indigo-300 sm:inline">
          {badge}
        </span>
      )}
    </Link>
  );
}
