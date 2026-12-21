"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert, apiErrors, Button, Field, Input } from "@/components/admin/ui";
import { bff } from "@/lib/bff";
import type { Dictionary } from "@/lib/i18n";

type FormProps = { lang: string; t: Dictionary; next: string };

const withNext = (path: string, next: string) => `${path}?next=${encodeURIComponent(next)}`;

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex w-full max-w-sm flex-col gap-5">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {children}
    </div>
  );
}

function useSubmit(t: Dictionary) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fields, setFields] = useState<Record<string, string>>({});
  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    setFields({});
    try {
      await fn();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setFields(r.fields);
      setError(r.general);
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, fields, run };
}

export function SiteLoginForm({ lang, t, next, title }: FormProps & { title: string }) {
  const a = t.account;
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { busy, error, fields, run } = useSubmit(t);
  return (
    <Shell title={title}>
      <form
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            await bff("/auth/site-login/", { body: { email, password }, locale: lang });
            router.push(next);
            router.refresh();
          });
        }}
      >
        <Field label={t.auth.emailLabel} error={fields.email}>
          <Input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
        </Field>
        <Field label={t.auth.passwordLabel} error={fields.password}>
          <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </Field>
        {error && <Alert>{error}</Alert>}
        <Button tone="brand" type="submit" disabled={busy}>
          {t.auth.logIn}
        </Button>
      </form>
      <div className="flex flex-col gap-2 text-sm">
        <Link href={withNext(`/${lang}/forgot-password`, next)} className="underline">
          {a.forgot}
        </Link>
        <p className="text-zinc-600">
          {a.noAccount}{" "}
          <Link href={withNext(`/${lang}/signup`, next)} className="font-medium underline">
            {a.signUp}
          </Link>
        </p>
      </div>
    </Shell>
  );
}

export function SignupForm({ lang, t, next }: FormProps) {
  const a = t.account;
  const router = useRouter();
  const [f, setF] = useState({ full_name: "", email: "", phone: "", password: "", code: "" });
  const [codeSent, setCodeSent] = useState(false);
  const { busy, error, fields, run } = useSubmit(t);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });

  return (
    <Shell title={a.signUpTitle}>
      <form
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            if (!codeSent) {
              // Step 1: text a code to the mobile; step 2 creates the account with it.
              await bff("/auth/otp/request/", { body: { phone: f.phone }, locale: lang });
              setCodeSent(true);
              return;
            }
            await bff("/auth/signup/", { body: f, locale: lang });
            router.push(next);
            router.refresh();
          });
        }}
      >
        <Field label={a.fullName} error={fields.full_name}>
          <Input value={f.full_name} onChange={set("full_name")} autoComplete="name" maxLength={150} required disabled={codeSent} />
        </Field>
        <Field label={t.auth.emailLabel} error={fields.email}>
          <Input type="email" value={f.email} onChange={set("email")} autoComplete="email" required disabled={codeSent} />
        </Field>
        <Field label={a.mobile} hint={a.mobileHint} error={fields.phone}>
          <Input type="tel" value={f.phone} onChange={set("phone")} autoComplete="tel" placeholder="07X XXX XXXX" required disabled={codeSent} />
        </Field>
        <Field label={t.auth.passwordLabel} hint={t.auth.newPasswordHint} error={fields.password}>
          <Input type="password" value={f.password} onChange={set("password")} autoComplete="new-password" required disabled={codeSent} />
        </Field>
        {codeSent && (
          <Field label={a.code} hint={a.codeHint} error={fields.code}>
            <Input inputMode="numeric" autoComplete="one-time-code" value={f.code} onChange={set("code")} maxLength={8} required autoFocus />
          </Field>
        )}
        {error && <Alert>{error}</Alert>}
        <Button tone="brand" type="submit" disabled={busy}>
          {codeSent ? a.createAccount : a.sendCode}
        </Button>
        {codeSent && (
          <button type="button" className="text-sm underline" onClick={() => setCodeSent(false)}>
            {a.editDetails}
          </button>
        )}
      </form>
      <p className="text-sm text-zinc-600">
        {a.haveAccount}{" "}
        <Link href={withNext(`/${lang}/login`, next)} className="font-medium underline">
          {t.auth.logIn}
        </Link>
      </p>
    </Shell>
  );
}

export function ForgotPasswordForm({ lang, t, next }: FormProps) {
  const a = t.account;
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const { busy, error, fields, run } = useSubmit(t);
  return (
    <Shell title={a.forgotTitle}>
      {sent ? (
        <Alert tone="green">{a.resetSent}</Alert>
      ) : (
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            void run(async () => {
              await bff("/auth/password-reset/", { body: { email }, locale: lang });
              setSent(true);
            });
          }}
        >
          <p className="text-sm text-zinc-600">{a.forgotHint}</p>
          <Field label={t.auth.emailLabel} error={fields.email}>
            <Input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
          </Field>
          {error && <Alert>{error}</Alert>}
          <Button tone="brand" type="submit" disabled={busy}>
            {a.sendLink}
          </Button>
        </form>
      )}
      <Link href={withNext(`/${lang}/login`, next)} className="text-sm underline">
        {a.backToLogin}
      </Link>
    </Shell>
  );
}

export function ResetPasswordForm({ lang, t, uid, token }: { lang: string; t: Dictionary; uid: string; token: string }) {
  const a = t.account;
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [done, setDone] = useState(false);
  const { busy, error, fields, run } = useSubmit(t);
  const mismatch = pw2 !== "" && pw !== pw2;
  return (
    <Shell title={a.resetTitle}>
      {done ? (
        <>
          <Alert tone="green">{a.resetDone}</Alert>
          <Link href={`/${lang}/login`} className="text-sm font-medium underline">
            {t.auth.logIn}
          </Link>
        </>
      ) : (
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (mismatch) return;
            void run(async () => {
              await bff("/auth/password-reset/confirm/", { body: { uid, token, new_password: pw }, locale: lang });
              setDone(true);
            });
          }}
        >
          <Field label={t.auth.newPassword} hint={t.auth.newPasswordHint} error={fields.new_password}>
            <Input type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} required autoFocus />
          </Field>
          <Field label={t.auth.confirmPassword} error={mismatch ? t.auth.passwordMismatch : undefined}>
            <Input type="password" autoComplete="new-password" value={pw2} onChange={(e) => setPw2(e.target.value)} required />
          </Field>
          {error && <Alert>{error}</Alert>}
          <Button tone="brand" type="submit" disabled={busy || mismatch}>
            {a.savePassword}
          </Button>
        </form>
      )}
    </Shell>
  );
}
