"use client";

import type { AuthResponse } from "./api";

/**
 * Temporary token storage for step 1 (sessionStorage, cleared when the tab closes).
 * TODO(step 3): move to httpOnly cookies set by a Next.js route handler before
 * bookings and payments go live, so scripts on the page can't read tokens.
 */
const KEY = "trustride.session";

export function saveSession(area: string, auth: AuthResponse) {
  sessionStorage.setItem(`${KEY}.${area}`, JSON.stringify(auth));
}

export function loadSession(area: string): AuthResponse | null {
  const raw = sessionStorage.getItem(`${KEY}.${area}`);
  return raw ? (JSON.parse(raw) as AuthResponse) : null;
}

export function clearSession(area: string) {
  sessionStorage.removeItem(`${KEY}.${area}`);
}
