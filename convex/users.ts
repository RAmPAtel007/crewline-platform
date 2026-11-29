import { v } from "convex/values";
import { action, internalMutation, mutation, query } from "./_generated/server";
import { internal } from "./_generated/api";

// Convex exposes deployment environment variables on process.env; this repo's
// convex/tsconfig.json has no Node types, so declare just what we use.
declare const process: { env: Record<string, string | undefined> };

// Constant-time comparison so response timing doesn't leak how much of a hash matched.
function timingSafeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

// Secure PBKDF2 Password Hashing with 100,000 iterations & SHA-256
async function hashPassword(password: string, salt: string): Promise<string> {
  const enc = new TextEncoder();
  const keyMaterial = await crypto.subtle.importKey(
    "raw",
    enc.encode(password),
    "PBKDF2",
    false,
    ["deriveBits", "deriveKey"]
  );
  const key = await crypto.subtle.deriveKey(
    {
      name: "PBKDF2",
      salt: enc.encode(salt),
      iterations: 100000,
      hash: "SHA-256",
    },
    keyMaterial,
    { name: "HMAC", hash: "SHA-256", length: 256 },
    true,
    ["sign"]
  );
  const exported = await crypto.subtle.exportKey("raw", key);
  return Array.from(new Uint8Array(exported))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

// 1. Register a new user with hashed password
export const registerUser = mutation({
  args: {
    name: v.string(),
    email: v.string(),
    password: v.string(),
  },
  handler: async (ctx, args) => {
    const email = args.email.toLowerCase().trim();
    const name = args.name.trim();

    if (!email || !email.includes("@")) {
      throw new Error("Please enter a valid email address.");
    }
    if (!name) {
      throw new Error("Please enter your name.");
    }
    if (!args.password || args.password.length < 6) {
      throw new Error("Password must be at least 6 characters long.");
    }

    // Check for existing user
    const existing = await ctx.db
      .query("users")
      .withIndex("by_email", (q) => q.eq("email", email))
      .first();

    if (existing) {
      throw new Error("An account with this email already exists. Please sign in.");
    }

    // Generate cryptographic salt and compute hash
    const salt = crypto.randomUUID();
    const passwordHash = await hashPassword(args.password, salt);
    const now = new Date().toISOString();

    const userId = await ctx.db.insert("users", {
      name,
      email,
      passwordHash,
      salt,
      provider: "credentials",
      createdAt: now,
      lastLoginAt: now,
    });

    // Create a 30-day session token
    const token = `sess_usr_${crypto.randomUUID().replace(/-/g, "")}`;
    const expiresAt = new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString();

    await ctx.db.insert("userSessions", {
      userId,
      token,
      expiresAt,
      createdAt: now,
    });

    return {
      token,
      user: {
        _id: userId,
        name,
        email,
        provider: "credentials",
      },
    };
  },
});

// 2. Login user with password verification
export const loginUser = mutation({
  args: {
    email: v.string(),
    password: v.string(),
  },
  handler: async (ctx, args) => {
    const email = args.email.toLowerCase().trim();

    const user = await ctx.db
      .query("users")
      .withIndex("by_email", (q) => q.eq("email", email))
      .first();

    if (!user) {
      throw new Error("Invalid email or password.");
    }

    if (user.provider === "google" && !user.passwordHash) {
      throw new Error("This account was created with Google. Please use Google Sign In.");
    }

    if (!user.passwordHash || !user.salt) {
      throw new Error("Account configuration error. Please reset your password.");
    }

    // Verify hash
    const computedHash = await hashPassword(args.password, user.salt);
    if (!timingSafeEqual(computedHash, user.passwordHash)) {
      throw new Error("Invalid email or password.");
    }

    const now = new Date().toISOString();
    await ctx.db.patch(user._id, { lastLoginAt: now });

    // Issue session token
    const token = `sess_usr_${crypto.randomUUID().replace(/-/g, "")}`;
    const expiresAt = new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString();

    await ctx.db.insert("userSessions", {
      userId: user._id,
      token,
      expiresAt,
      createdAt: now,
    });

    return {
      token,
      user: {
        _id: user._id,
        name: user.name,
        email: user.email,
        avatarUrl: user.avatarUrl,
        provider: user.provider,
      },
    };
  },
});

// 3. Google sign-in.
//
// The browser sends the raw ID token ("credential") from Google Identity Services.
// This action verifies it with Google (signature, expiry, audience = our client ID,
// issuer, verified email) before any account is touched. The account upsert is an
// internal mutation, so nobody can sign in by sending an arbitrary email/googleId.
const GOOGLE_ISSUERS = new Set(["accounts.google.com", "https://accounts.google.com"]);

export const signInWithGoogle = action({
  args: { credential: v.string() },
  handler: async (ctx, args): Promise<{ token: string; user: any }> => {
    const clientId = process.env.GOOGLE_CLIENT_ID;
    if (!clientId) {
      throw new Error(
        "Google sign-in is not configured on the server. Set GOOGLE_CLIENT_ID in the Convex deployment's environment variables."
      );
    }
    if (!args.credential || args.credential.split(".").length !== 3) {
      throw new Error("Google sign-in failed: the token is malformed.");
    }

    // Google's tokeninfo endpoint checks the signature and expiry for us.
    const res = await fetch(
      `https://oauth2.googleapis.com/tokeninfo?id_token=${encodeURIComponent(args.credential)}`
    );
    if (!res.ok) {
      throw new Error("Google sign-in failed: Google rejected the token. Please try again.");
    }
    const info: Record<string, string> = await res.json();

    if (info.aud !== clientId) {
      throw new Error("Google sign-in failed: the token was issued for a different app.");
    }
    if (!GOOGLE_ISSUERS.has(info.iss)) {
      throw new Error("Google sign-in failed: unexpected token issuer.");
    }
    if (Number(info.exp) * 1000 < Date.now()) {
      throw new Error("Google sign-in failed: the token has expired. Please try again.");
    }
    if (info.email_verified !== "true" || !info.email || !info.sub) {
      throw new Error("Google sign-in failed: your Google email address is not verified.");
    }

    // Same-file call: annotate the result to avoid TypeScript circularity (Convex guidelines).
    const session: { token: string; user: any } = await ctx.runMutation(internal.users.upsertGoogleUser, {
      email: info.email,
      name: info.name || info.email.split("@")[0],
      googleId: info.sub,
      avatarUrl: info.picture,
    });
    return session;
  },
});

// Internal only: called by signInWithGoogle after the token has been verified.
export const upsertGoogleUser = internalMutation({
  args: {
    email: v.string(),
    name: v.string(),
    googleId: v.string(),
    avatarUrl: v.optional(v.string()),
  },
  handler: async (ctx, args) => {
    const email = args.email.toLowerCase().trim();
    const now = new Date().toISOString();

    let user = await ctx.db
      .query("users")
      .withIndex("by_googleId", (q) => q.eq("googleId", args.googleId))
      .first();

    if (!user) {
      // Check if user exists by email
      user = await ctx.db
        .query("users")
        .withIndex("by_email", (q) => q.eq("email", email))
        .first();

      if (user) {
        // Link Google ID to existing account
        await ctx.db.patch(user._id, {
          googleId: args.googleId,
          avatarUrl: args.avatarUrl || user.avatarUrl,
          lastLoginAt: now,
        });
      } else {
        // Create brand new Google user
        const newUserId = await ctx.db.insert("users", {
          name: args.name.trim(),
          email,
          googleId: args.googleId,
          avatarUrl: args.avatarUrl,
          provider: "google",
          createdAt: now,
          lastLoginAt: now,
        });
        user = await ctx.db.get(newUserId);
      }
    } else {
      await ctx.db.patch(user._id, {
        avatarUrl: args.avatarUrl || user.avatarUrl,
        lastLoginAt: now,
      });
    }

    if (!user) {
      throw new Error("Failed to process Google sign-in.");
    }

    // Issue session token
    const token = `sess_usr_${crypto.randomUUID().replace(/-/g, "")}`;
    const expiresAt = new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString();

    await ctx.db.insert("userSessions", {
      userId: user._id,
      token,
      expiresAt,
      createdAt: now,
    });

    return {
      token,
      user: {
        _id: user._id,
        name: user.name,
        email: user.email,
        avatarUrl: user.avatarUrl,
        provider: user.provider,
      },
    };
  },
});

// 4. Get Current User by session token
export const getCurrentUser = query({
  args: {
    token: v.optional(v.string()),
  },
  handler: async (ctx, args) => {
    if (!args.token) return null;

    const session = await ctx.db
      .query("userSessions")
      .withIndex("by_token", (q) => q.eq("token", args.token!))
      .first();

    if (!session) return null;

    // Check expiration
    if (new Date(session.expiresAt).getTime() < Date.now()) {
      return null;
    }

    const user = await ctx.db.get(session.userId);
    if (!user) return null;

    return {
      _id: user._id,
      name: user.name,
      email: user.email,
      avatarUrl: user.avatarUrl,
      provider: user.provider,
      createdAt: user.createdAt,
    };
  },
});

// 5. Logout User
export const logoutUser = mutation({
  args: {
    token: v.string(),
  },
  handler: async (ctx, args) => {
    const session = await ctx.db
      .query("userSessions")
      .withIndex("by_token", (q) => q.eq("token", args.token))
      .first();

    if (session) {
      await ctx.db.delete(session._id);
    }
    return true;
  },
});
