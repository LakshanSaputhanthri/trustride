"use client";

import { useState } from "react";

import { ApiError, type Me } from "@/lib/api";
import { bff } from "@/lib/bff";
import type { Dictionary } from "@/lib/i18n";

/** Email + password login for the admin and driver portals. Accounts are set up by TrustRide. */
export function PasswordLoginForm({
  t,
  locale,
  onSuccess,
}: {
  t: Dictionary["auth"];
  locale: string;
  onSuccess: (user: Me) => void;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      // The /bff bridge keeps the tokens in httpOnly cookies and returns only the user.
      const res = await bff<{ user: Me }>("/auth/login/", { body: { email, password }, locale });
      onSuccess(res.user);
    } catch (err) {
      setError(err instanceof ApiError ? apiErrorText(err, t.genericError) : t.genericError);
    } finally {
      setBusy(false);
    }
  }

  const input =
    "w-full rounded-lg border border-zinc-300 px-3 py-2 text-base outline-none focus:border-zinc-900 focus:ring-1 focus:ring-zinc-900";

  return (
    <form
      className="flex w-full max-w-sm flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      <label className="flex flex-col gap-1.5 text-sm font-medium">
        {t.emailLabel}
        <input
          className={input}
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
          autoFocus
        />
      </label>
      <label className="flex flex-col gap-1.5 text-sm font-medium">
        {t.passwordLabel}
        <input
          className={input}
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
      </label>

      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}

      <button className="w-full rounded-lg bg-zinc-900 px-4 py-2.5 font-medium text-white hover:opacity-90 disabled:opacity-50" disabled={busy} type="submit">
        {t.logIn}
      </button>
      <p className="text-center text-sm text-zinc-500">{t.forgotPassword}</p>
    </form>
  );
}

/** The API's message: `detail`, else the first field error, else the fallback. */
export function apiErrorText(err: ApiError, fallback: string): string {
  if (typeof err.data.detail === "string") return err.data.detail;
  const first = Object.values(err.data).find((v) => Array.isArray(v) && typeof v[0] === "string") as string[] | undefined;
  return first?.[0] ?? fallback;
}
