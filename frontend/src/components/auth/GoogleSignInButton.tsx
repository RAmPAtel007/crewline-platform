"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Script from "next/script";
import { AlertCircle, Loader2 } from "lucide-react";

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (config: any) => void;
          renderButton: (parent: HTMLElement, options: any) => void;
          prompt: () => void;
          cancel: () => void;
        };
      };
    };
  }
}

interface GoogleSignInButtonProps {
  /** Receives the raw Google ID token. Send it to the server, which verifies it with Google. */
  onCredential: (credential: string) => Promise<void> | void;
  onError?: (err: Error) => void;
  text?: string;
}

// Google Identity Services keeps ONE global configuration, so initialize it once per
// client id and route its callback to whichever button is currently mounted.
let initializedClientId: string | null = null;
let activeHandler: ((response: { credential?: string }) => void) | null = null;

const GoogleLogo = () => (
  <svg className="h-4 w-4" viewBox="0 0 24 24" aria-hidden>
    <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
    <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
    <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z" />
    <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z" />
  </svg>
);

export function GoogleSignInButton({ onCredential, onError, text = "Continue with Google" }: GoogleSignInButtonProps) {
  const clientId = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || "";
  const containerRef = useRef<HTMLDivElement>(null);
  const [sdkReady, setSdkReady] = useState(false);
  const [sdkFailed, setSdkFailed] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [showSetupHelp, setShowSetupHelp] = useState(false);

  // Keep the latest callbacks in refs so re-renders never re-initialize Google.
  const onCredentialRef = useRef(onCredential);
  const onErrorRef = useRef(onError);
  onCredentialRef.current = onCredential;
  onErrorRef.current = onError;

  const handleResponse = useCallback(async (response: { credential?: string }) => {
    if (!response?.credential) {
      onErrorRef.current?.(new Error("Google did not return a sign-in token. Please try again."));
      return;
    }
    setIsLoading(true);
    try {
      await onCredentialRef.current(response.credential);
    } catch (err: any) {
      onErrorRef.current?.(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setIsLoading(false);
    }
  }, []);

  // The script may already be loaded from an earlier page (Next's onLoad only fires the
  // first time), so also check for it on mount. Before, the button never appeared after
  // navigating between /login and /signup.
  useEffect(() => {
    if (window.google?.accounts?.id) setSdkReady(true);
  }, []);

  useEffect(() => {
    if (!clientId || !sdkReady || !window.google?.accounts?.id || !containerRef.current) return;
    activeHandler = handleResponse;
    try {
      if (initializedClientId !== clientId) {
        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: (response: { credential?: string }) => activeHandler?.(response),
          ux_mode: "popup",
          auto_select: false,
          cancel_on_tap_outside: true,
        });
        initializedClientId = clientId;
      }
      containerRef.current.innerHTML = "";
      window.google.accounts.id.renderButton(containerRef.current, {
        theme: "filled_black",
        size: "large",
        shape: "pill",
        text: "continue_with",
        logo_alignment: "left",
        width: Math.min(400, containerRef.current.offsetWidth || 320),
      });
    } catch (err: any) {
      setSdkFailed(true);
      onErrorRef.current?.(new Error(`Google sign-in could not start: ${err?.message || err}`));
    }
    return () => {
      if (activeHandler === handleResponse) activeHandler = null;
    };
  }, [clientId, sdkReady, handleResponse]);

  // Not configured: explain instead of signing everyone into a shared demo account.
  if (!clientId) {
    return (
      <div className="w-full">
        <button
          type="button"
          onClick={() => setShowSetupHelp((s) => !s)}
          aria-expanded={showSetupHelp}
          className="flex h-12 w-full items-center justify-center gap-3 rounded-xl border border-white/10 bg-white/[0.03] px-4 text-[15px] font-medium text-slate-400 transition-colors hover:bg-white/[0.06]"
        >
          <GoogleLogo />
          <span>{text}</span>
          <span className="rounded-full border border-amber-400/30 bg-amber-400/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-300">
            Not set up
          </span>
        </button>
        {showSetupHelp && (
          <div className="mt-2 flex items-start gap-2 rounded-xl border border-white/10 bg-slate-900/80 p-3 text-xs leading-relaxed text-slate-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
            <p>
              Google sign-in needs an OAuth client ID. Add <code className="font-mono text-indigo-300">NEXT_PUBLIC_GOOGLE_CLIENT_ID</code> to the
              frontend env and <code className="font-mono text-indigo-300">GOOGLE_CLIENT_ID</code> to the Convex deployment. Until then, use email and
              password.
            </p>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="flex w-full flex-col items-center">
      <Script
        src="https://accounts.google.com/gsi/client"
        strategy="afterInteractive"
        onReady={() => setSdkReady(true)}
        onError={() => setSdkFailed(true)}
      />
      <div className="relative flex w-full justify-center">
        <div ref={containerRef} className={`flex min-h-[44px] w-full justify-center ${isLoading ? "pointer-events-none opacity-40" : ""}`} />
        {(isLoading || (!sdkReady && !sdkFailed)) && (
          <div className="absolute inset-0 flex items-center justify-center gap-2 text-sm text-slate-400">
            <Loader2 className="h-4 w-4 animate-spin" />
            {isLoading ? "Verifying your Google account…" : "Loading Google sign-in…"}
          </div>
        )}
      </div>
      {sdkFailed && (
        <p className="mt-2 flex items-center gap-1.5 text-xs text-rose-300">
          <AlertCircle className="h-3.5 w-3.5" /> Couldn&apos;t load Google sign-in. Check your connection or use email and password.
        </p>
      )}
    </div>
  );
}
