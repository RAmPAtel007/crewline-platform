"use client";

import React, { useEffect, useRef, useState } from "react";
import Script from "next/script";
import { Loader2, Sparkles, AlertCircle, Check } from "lucide-react";

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (config: any) => void;
          renderButton: (parent: HTMLElement, options: any) => void;
          prompt: () => void;
        };
      };
    };
  }
}

interface GoogleSignInButtonProps {
  onSuccess: (data: {
    email: string;
    name: string;
    googleId: string;
    avatarUrl?: string;
  }) => Promise<void> | void;
  onError?: (err: Error) => void;
  text?: string;
}

// Lightweight JWT Decoder without heavy external dependencies
function decodeJwt(token: string) {
  try {
    const base64Url = token.split(".")[1];
    const base64 = base64Url.replace(/-/g, "+").replace(/_/g, "/");
    const jsonPayload = decodeURIComponent(
      atob(base64)
        .split("")
        .map((c) => "%" + ("00" + c.charCodeAt(0).toString(16)).slice(-2))
        .join("")
    );
    return JSON.parse(jsonPayload);
  } catch {
    return null;
  }
}

export function GoogleSignInButton({
  onSuccess,
  onError,
  text = "Continue with Google",
}: GoogleSignInButtonProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [isScriptLoaded, setIsScriptLoaded] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [showDemoModal, setShowDemoModal] = useState(false);

  const clientId = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || "";

  useEffect(() => {
    if (isScriptLoaded && window.google && clientId && containerRef.current) {
      try {
        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: async (response: any) => {
            if (response.credential) {
              setIsLoading(true);
              try {
                const payload = decodeJwt(response.credential);
                if (payload) {
                  await onSuccess({
                    email: payload.email,
                    name: payload.name || payload.email.split("@")[0],
                    googleId: payload.sub,
                    avatarUrl: payload.picture,
                  });
                }
              } catch (err: any) {
                if (onError) onError(err);
              } finally {
                setIsLoading(false);
              }
            }
          },
        });

        // Optionally render the official Google button if configured
        containerRef.current.innerHTML = "";
        window.google.accounts.id.renderButton(containerRef.current, {
          theme: "outline",
          size: "large",
          width: 320,
          text: "continue_with",
          shape: "rectangular",
          logo_alignment: "left",
        });
      } catch (err) {
        console.warn("Google SDK init notice:", err);
      }
    }
  }, [isScriptLoaded, clientId, onSuccess, onError]);

  const handleCustomClick = () => {
    if (clientId && window.google) {
      try {
        window.google.accounts.id.prompt();
      } catch {
        setShowDemoModal(true);
      }
    } else {
      // If client ID is not yet provided, show the setup & demo helper modal
      setShowDemoModal(true);
    }
  };

  const handleDemoSignIn = async () => {
    setIsLoading(true);
    try {
      await onSuccess({
        email: "demo.developer@crewline.ai",
        name: "Demo Developer (Google)",
        googleId: "google-demo-user-1029384756",
        avatarUrl: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80",
      });
      setShowDemoModal(false);
    } catch (err: any) {
      if (onError) onError(err);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <>
      <Script
        src="https://accounts.google.com/gsi/client"
        strategy="afterInteractive"
        onLoad={() => setIsScriptLoaded(true)}
      />

      {clientId ? (
        <div className="w-full flex flex-col items-center">
          <div ref={containerRef} className="w-full flex justify-center my-1 min-h-[40px]" />
        </div>
      ) : (
        <button
          type="button"
          onClick={handleCustomClick}
          disabled={isLoading}
          className="group flex h-12 w-full cursor-pointer items-center justify-center gap-3 rounded-xl border border-white/10 bg-white/[0.03] px-4 text-[15px] font-medium text-slate-200 transition-[background-color,border-color,transform] duration-200 hover:-translate-y-0.5 hover:border-white/20 hover:bg-white/[0.07] disabled:translate-y-0 disabled:opacity-50"
        >
          {isLoading ? (
            <Loader2 className="w-4 h-4 animate-spin text-slate-400" />
          ) : (
            <svg className="w-4 h-4" viewBox="0 0 24 24">
              <path
                fill="#4285F4"
                d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
              />
              <path
                fill="#34A853"
                d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
              />
              <path
                fill="#FBBC05"
                d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
              />
              <path
                fill="#EA4335"
                d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
              />
            </svg>
          )}
          <span>{text}</span>
        </button>
      )}

      {/* Helper / Demo modal if NEXT_PUBLIC_GOOGLE_CLIENT_ID is not configured yet */}
      {showDemoModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm animate-in fade-in duration-150">
          <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl space-y-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400">
                <Sparkles className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white">Google OAuth SDK</h3>
                <p className="text-xs text-slate-400">Google Identity Services integration</p>
              </div>
            </div>

            <div className="p-3.5 rounded-xl bg-slate-800/60 border border-slate-700/60 text-xs text-slate-300 space-y-2">
              <div className="flex items-start gap-2">
                <AlertCircle className="w-4 h-4 text-blue-400 shrink-0 mt-0.5" />
                <p>
                  To connect live production Google accounts, add your Google Client ID to <code className="text-blue-300 font-mono">.env.local</code>:
                </p>
              </div>
              <div className="p-2 bg-slate-950 rounded-lg font-mono text-[11px] text-slate-300 select-all overflow-x-auto">
                NEXT_PUBLIC_GOOGLE_CLIENT_ID=your-id.apps.googleusercontent.com
              </div>
            </div>

            <div className="space-y-2 pt-1">
              <button
                type="button"
                onClick={handleDemoSignIn}
                disabled={isLoading}
                className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold shadow-lg shadow-blue-500/20 transition-all cursor-pointer"
              >
                {isLoading ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <>
                    <Check className="w-4 h-4" />
                    <span>Test Instant Google Sign-In (Demo User)</span>
                  </>
                )}
              </button>

              <button
                type="button"
                onClick={() => setShowDemoModal(false)}
                className="w-full py-2 px-4 rounded-xl bg-transparent hover:bg-slate-800 text-slate-400 hover:text-slate-200 text-xs font-medium transition-colors cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
