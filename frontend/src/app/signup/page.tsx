"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Mail, Lock, User, Eye, EyeOff, ArrowRight, Loader2, Check, X } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { GoogleSignInButton } from "@/components/auth/GoogleSignInButton";
import { AuthDivider, AuthError, AuthField, AuthShell, SubmitButton } from "@/components/auth/AuthShell";

const STRENGTH = [
  { label: "Too short", bar: "bg-rose-500", text: "text-rose-300" },
  { label: "Weak", bar: "bg-rose-400", text: "text-rose-300" },
  { label: "Okay", bar: "bg-amber-400", text: "text-amber-300" },
  { label: "Good", bar: "bg-emerald-400", text: "text-emerald-300" },
  { label: "Strong", bar: "bg-emerald-400", text: "text-emerald-300" },
];

function passwordScore(pw: string): number {
  if (pw.length < 6) return 0;
  let score = 1;
  if (pw.length >= 10) score++;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score++;
  if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) score++;
  return score;
}

export default function SignUpPage() {
  const router = useRouter();
  const { register, loginWithGoogle, user, isLoading: authLoading } = useAuth();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // If already logged in, redirect to dashboard
  useEffect(() => {
    if (!authLoading && user) {
      router.push("/dashboard");
    }
  }, [user, authLoading, router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setErrorMessage("Please enter your name.");
      return;
    }
    if (!email.trim() || !email.includes("@")) {
      setErrorMessage("Please enter a valid email address.");
      return;
    }
    if (password.length < 6) {
      setErrorMessage("Password must be at least 6 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setErrorMessage("Passwords do not match.");
      return;
    }

    setIsSubmitting(true);
    setErrorMessage(null);

    try {
      await register(name.trim(), email.trim(), password);
      router.push("/dashboard");
    } catch (err: any) {
      setErrorMessage(err.message || "Failed to create account.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleGoogleSuccess = async (data: {
    email: string;
    name: string;
    googleId: string;
    avatarUrl?: string;
  }) => {
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      await loginWithGoogle(data);
      router.push("/dashboard");
    } catch (err: any) {
      setErrorMessage(err.message || "Google registration failed.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const score = passwordScore(password);
  const strength = STRENGTH[score];
  const passwordsMatch = confirmPassword.length > 0 && password === confirmPassword;

  const toggle = (
    <button
      type="button"
      onClick={() => setShowPassword((prev) => !prev)}
      aria-label={showPassword ? "Hide password" : "Show password"}
      className="flex h-9 w-9 items-center justify-center rounded-lg text-slate-500 transition-colors hover:bg-white/5 hover:text-slate-200"
    >
      {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
    </button>
  );

  return (
    <AuthShell
      title="Create your account"
      subtitle="Start running agent fleets on your repos in minutes."
      footer={
        <>
          Already have an account?{" "}
          <Link href="/login" className="font-semibold text-indigo-300 underline-offset-4 transition-colors hover:text-indigo-200 hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      {errorMessage && <AuthError message={errorMessage} />}

      <form onSubmit={handleSubmit} className="space-y-4">
        <AuthField
          label="Full name"
          icon={User}
          type="text"
          required
          autoComplete="name"
          placeholder="Ada Lovelace"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <AuthField
          label="Email"
          icon={Mail}
          type="email"
          required
          autoComplete="email"
          placeholder="you@company.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <AuthField
          label="Password"
          icon={Lock}
          type={showPassword ? "text" : "password"}
          required
          autoComplete="new-password"
          placeholder="At least 6 characters"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          trailing={toggle}
          hint={
            password.length > 0 && (
              <span className="mt-2 flex items-center gap-3 animate-in fade-in duration-200">
                <span className="flex flex-1 gap-1">
                  {[1, 2, 3, 4].map((i) => (
                    <span
                      key={i}
                      className={`h-1 flex-1 rounded-full transition-colors duration-300 ${i <= Math.max(score, 1) ? strength.bar : "bg-white/10"}`}
                    />
                  ))}
                </span>
                <span className={`w-16 text-right text-xs font-medium ${strength.text}`}>{strength.label}</span>
              </span>
            )
          }
        />
        <AuthField
          label="Confirm password"
          icon={Lock}
          type={showPassword ? "text" : "password"}
          required
          autoComplete="new-password"
          placeholder="Type it again"
          value={confirmPassword}
          onChange={(e) => setConfirmPassword(e.target.value)}
          trailing={
            confirmPassword.length > 0 ? (
              <span
                className={`mr-1.5 flex h-6 w-6 items-center justify-center rounded-full animate-in zoom-in-50 duration-200 ${
                  passwordsMatch ? "bg-emerald-500/15 text-emerald-300" : "bg-rose-500/15 text-rose-300"
                }`}
                aria-label={passwordsMatch ? "Passwords match" : "Passwords don't match"}
              >
                {passwordsMatch ? <Check className="h-3.5 w-3.5" /> : <X className="h-3.5 w-3.5" />}
              </span>
            ) : undefined
          }
        />

        <SubmitButton loading={isSubmitting}>
          {isSubmitting ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <>
              Create account <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </>
          )}
        </SubmitButton>
      </form>

      <AuthDivider />

      <GoogleSignInButton text="Sign up with Google" onSuccess={handleGoogleSuccess} onError={(err) => setErrorMessage(err.message)} />
    </AuthShell>
  );
}
