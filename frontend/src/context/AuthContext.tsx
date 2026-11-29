"use client";

import React, { createContext, useContext, useState, useEffect, useMemo } from "react";
import { useQuery, useMutation, useAction } from "convex/react";
import { api } from "convex/_generated/api";

export interface UserProfile {
  _id: string;
  name: string;
  email: string;
  avatarUrl?: string;
  provider: "credentials" | "google";
  createdAt?: string;
}

interface AuthContextType {
  user: UserProfile | null;
  token: string | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<UserProfile>;
  register: (name: string, email: string, password: string) => Promise<UserProfile>;
  /** Sign in with the raw Google ID token; the server verifies it with Google. */
  loginWithGoogle: (credential: string) => Promise<UserProfile>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

/**
 * Convex wraps errors thrown in functions as
 * "[CONVEX M(users:loginUser)] [Request ID: …] Server Error Uncaught Error: <message> at handler (…)".
 * Pages showed that whole string; keep only the human message.
 */
function cleanAuthError(err: unknown): Error {
  const raw = err instanceof Error ? err.message : String(err);
  const match = raw.match(/Uncaught Error:\s*([\s\S]*?)(?:\s+at\s+\S+\s*\(|\n|$)/);
  const message = (match ? match[1] : raw.replace(/^\[CONVEX[^\]]*\]\s*(\[Request ID:[^\]]*\]\s*)?/, "")).trim();
  if (/Could not find public function/i.test(raw)) {
    return new Error("This sign-in method isn't available on the server yet. Please use email and password.");
  }
  return new Error(message || "Something went wrong. Please try again.");
}

async function withCleanErrors<T>(fn: () => Promise<T>): Promise<T> {
  try {
    return await fn();
  } catch (err) {
    throw cleanAuthError(err);
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [localUser, setLocalUser] = useState<UserProfile | null>(null);
  const [isReadingStorage, setIsReadingStorage] = useState<boolean>(true);

  // Initialize token from storage
  useEffect(() => {
    try {
      const storedToken = localStorage.getItem("crewline_auth_token");
      const storedUser = localStorage.getItem("crewline_user_cache");
      if (storedToken) {
        setToken(storedToken);
      }
      if (storedUser) {
        setLocalUser(JSON.parse(storedUser));
      }
    } catch (err) {
      console.error("Failed to read auth state:", err);
    } finally {
      setIsReadingStorage(false);
    }
  }, []);

  // Convex Reactive Query for active user
  const currentUserQuery = useQuery(
    api.users.getCurrentUser,
    token ? { token } : "skip"
  );

  // Convex Mutations
  const registerMutation = useMutation(api.users.registerUser);
  const loginMutation = useMutation(api.users.loginUser);
  const googleSignInAction = useAction(api.users.signInWithGoogle);
  const logoutMutation = useMutation(api.users.logoutUser);

  // Sync convex user to local cache
  useEffect(() => {
    if (currentUserQuery) {
      setLocalUser(currentUserQuery as unknown as UserProfile);
      try {
        localStorage.setItem(
          "crewline_user_cache",
          JSON.stringify(currentUserQuery)
        );
      } catch {}
    } else if (currentUserQuery === null && token) {
      // Session expired on server
      localStorage.removeItem("crewline_auth_token");
      localStorage.removeItem("crewline_user_cache");
      setToken(null);
      setLocalUser(null);
    }
  }, [currentUserQuery, token]);

  const activeUser = currentUserQuery !== undefined ? (currentUserQuery as unknown as UserProfile | null) : localUser;
  // Still loading until storage is read and, if a token exists, the server confirmed it.
  // (It used to report "loaded" before the session check, so pages acted on a stale cache.)
  const isLoading = isReadingStorage || (Boolean(token) && currentUserQuery === undefined);

  // Login handler
  const login = async (email: string, password: string): Promise<UserProfile> => {
    const res = await withCleanErrors(() => loginMutation({ email, password }));
    const userProfile = res.user as unknown as UserProfile;
    setToken(res.token);
    setLocalUser(userProfile);
    try {
      localStorage.setItem("crewline_auth_token", res.token);
      localStorage.setItem("crewline_user_cache", JSON.stringify(userProfile));
    } catch {}
    return userProfile;
  };

  // Register handler
  const register = async (
    name: string,
    email: string,
    password: string
  ): Promise<UserProfile> => {
    const res = await withCleanErrors(() => registerMutation({ name, email, password }));
    const userProfile = res.user as unknown as UserProfile;
    setToken(res.token);
    setLocalUser(userProfile);
    try {
      localStorage.setItem("crewline_auth_token", res.token);
      localStorage.setItem("crewline_user_cache", JSON.stringify(userProfile));
    } catch {}
    return userProfile;
  };

  // Google Login handler: the credential is verified server-side before any account is used.
  const loginWithGoogle = async (credential: string): Promise<UserProfile> => {
    const res = await withCleanErrors(() => googleSignInAction({ credential }));
    const userProfile = res.user as unknown as UserProfile;
    setToken(res.token);
    setLocalUser(userProfile);
    try {
      localStorage.setItem("crewline_auth_token", res.token);
      localStorage.setItem("crewline_user_cache", JSON.stringify(userProfile));
    } catch {}
    return userProfile;
  };

  // Logout handler
  const logout = async () => {
    if (token) {
      try {
        await logoutMutation({ token });
      } catch (err) {
        console.warn("Logout mutation warning:", err);
      }
    }
    localStorage.removeItem("crewline_auth_token");
    localStorage.removeItem("crewline_user_cache");
    setToken(null);
    setLocalUser(null);
  };

  const value = useMemo(
    () => ({
      user: activeUser,
      token,
      isLoading,
      login,
      register,
      loginWithGoogle,
      logout,
    }),
    [activeUser, token, isLoading]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
