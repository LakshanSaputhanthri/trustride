"use client";

import { useSyncExternalStore } from "react";

/**
 * Small UI preferences in sessionStorage (e.g. which company the admin picked).
 * Auth tokens are NOT stored here: they live in httpOnly cookies set by /bff.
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
