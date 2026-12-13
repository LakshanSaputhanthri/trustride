"use client";

import { useCallback, useEffect, useState } from "react";

import { useAdmin } from "./context";

type State<T> = { key: string | null; data: T | null; error: unknown };

/** Load `path` from the API; pass null to skip. Re-fetches when path or company change. */
export function useResource<T>(path: string | null) {
  const { request, company } = useAdmin();
  const [version, setVersion] = useState(0);
  const key = path === null ? null : `${company?.company_slug}|${path}|${version}`;
  const [state, setState] = useState<State<T>>({ key: null, data: null, error: null });

  useEffect(() => {
    if (path === null || key === null) return;
    let cancelled = false;
    request<T>(path).then(
      (data) => !cancelled && setState({ key, data, error: null }),
      (error) => !cancelled && setState((s) => ({ key, data: s.data, error })),
    );
    return () => {
      cancelled = true;
    };
  }, [key, path, request]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return {
    data: state.data,
    error: state.key === key ? state.error : null,
    loading: key !== null && state.key !== key,
    reload,
  };
}
