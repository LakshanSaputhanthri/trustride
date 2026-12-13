"use client";

import { useSyncExternalStore } from "react";

import type { AuthResponse } from "./api";

/**
 * Temporary token storage (sessionStorage, cleared when the tab closes).
 * TODO(step 3): move to httpOnly cookies set by a Next.js route handler before
 * bookings and payments go live, so scripts on the page can't read tokens.
 */
const PREFIX = "trustride.";
const EVENT = "trustride-storage";

export function setStored(key: string, value: string | null) {
  if (value === null) sessionStorage.removeItem(PREFIX + key);
  else sessionStorage.setItem(PREFIX + key, value);
  window.dispatchEvent(new Event(EVENT));
}

function subscribe(callback: () => void) {
  window.addEventListener(EVENT, callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener(EVENT, callback);
    window.removeEventListener("storage", callback);
  };
}

/** Reactive sessionStorage value. Renders null on the server and during hydration. */
export function useStored(key: string): string | null {
  return useSyncExternalStore(
    subscribe,
    () => sessionStorage.getItem(PREFIX + key),
    () => null,
  );
}

/** True once running in the browser (after hydration). */
export function useIsClient(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
}

export function saveSession(area: string, auth: AuthResponse) {
  setStored(`session.${area}`, JSON.stringify(auth));
}

export function clearSession(area: string) {
  setStored(`session.${area}`, null);
}

export function parseSession(raw: string | null): AuthResponse | null {
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthResponse;
  } catch {
    return null;
  }
}
