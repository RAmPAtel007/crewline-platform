"use client";

import React, { createContext, useContext, useState, useEffect, useMemo } from "react";
import { useQuery, useMutation } from "convex/react";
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
  loginWithGoogle: (payload: {
    email: string;
    name: string;
    googleId: string;
    avatarUrl?: string;
  }) => Promise<UserProfile>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [localUser, setLocalUser] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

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
      setIsLoading(false);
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
  const googleLoginMutation = useMutation(api.users.loginWithGoogle);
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

  // Login handler
  const login = async (email: string, password: string): Promise<UserProfile> => {
    const res = await loginMutation({ email, password });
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
    const res = await registerMutation({ name, email, password });
    const userProfile = res.user as unknown as UserProfile;
    setToken(res.token);
    setLocalUser(userProfile);
    try {
      localStorage.setItem("crewline_auth_token", res.token);
      localStorage.setItem("crewline_user_cache", JSON.stringify(userProfile));
    } catch {}
    return userProfile;
  };

  // Google Login handler
  const loginWithGoogle = async (payload: {
    email: string;
    name: string;
    googleId: string;
    avatarUrl?: string;
  }): Promise<UserProfile> => {
    const res = await googleLoginMutation(payload);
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
