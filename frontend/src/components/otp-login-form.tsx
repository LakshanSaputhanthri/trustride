"use client";

import { useEffect, useState } from "react";

import { api, ApiError, type AuthResponse } from "@/lib/api";
import { fill, type Dictionary } from "@/lib/i18n";
import { saveSession } from "@/lib/session";

type Props = {
  t: Dictionary["auth"];
  locale: string;
  /** "site" = customer on a company website; "staff" = admin / driver portal */
  portal: "site" | "staff";
  /** Where the session is stored: the company slug, "admin" or "driver" */
  area: string;
  tenant?: string;
  onSuccess: (auth: AuthResponse) => void;
};

export function OtpLoginForm({ t, locale, portal, area, tenant, onSuccess }: Props) {
  const [step, setStep] = useState<"phone" | "code">("phone");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [resendIn, setResendIn] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (resendIn <= 0) return;
    const id = setTimeout(() => setResendIn((s) => s - 1), 1000);
    return () => clearTimeout(id);
  }, [resendIn]);

  function errorText(err: unknown) {
    if (err instanceof ApiError) {
      const phoneErr = (err.data.phone as string[] | undefined)?.[0];
      return phoneErr ?? err.message;
    }
    return t.genericError;
  }

  async function requestCode() {
    setBusy(true);
    setError(null);
    try {
      const res = await api<{ resend_in: number }>("/auth/otp/request/", {
        body: { phone },
        tenant,
        locale,
      });
      setResendIn(res.resend_in);
      setStep("code");
    } catch (err) {
      if (err instanceof ApiError && typeof err.data.resend_in === "number") {
        setResendIn(err.data.resend_in);
        setStep("code");
      }
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function verify() {
    setBusy(true);
    setError(null);
    try {
      const auth = await api<AuthResponse>("/auth/otp/verify/", {
        body: { phone, code, portal },
        tenant,
        locale,
      });
      saveSession(area, auth);
      onSuccess(auth);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const input =
    "w-full rounded-lg border border-zinc-300 px-3 py-2 text-base outline-none focus:border-zinc-900 focus:ring-1 focus:ring-zinc-900";
  const button =
    "w-full rounded-lg bg-zinc-900 px-4 py-2.5 font-medium text-white disabled:opacity-50";

  return (
    <form
      className="flex w-full max-w-sm flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        void (step === "phone" ? requestCode() : verify());
      }}
    >
      {step === "phone" ? (
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t.phoneLabel}
          <input
            className={input}
            type="tel"
            inputMode="tel"
            autoComplete="tel"
            placeholder={t.phonePlaceholder}
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            required
          />
        </label>
      ) : (
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {fill(t.codeLabel, { phone })}
          <input
            className={`${input} tracking-[0.5em]`}
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="\d{6}"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
            required
            autoFocus
          />
        </label>
      )}

      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}

      <button className={button} disabled={busy} type="submit">
        {step === "phone" ? t.sendCode : t.verify}
      </button>

      {step === "code" && (
        <div className="flex justify-between text-sm">
          <button type="button" className="underline" onClick={() => setStep("phone")}>
            {t.changeNumber}
          </button>
          {resendIn > 0 ? (
            <span className="text-zinc-500">{fill(t.resendIn, { seconds: resendIn })}</span>
          ) : (
            <button type="button" className="underline" onClick={() => void requestCode()} disabled={busy}>
              {t.resend}
            </button>
          )}
        </div>
      )}
    </form>
  );
}
