"use client";

import { useState } from "react";

import { Alert, Button, Card, Field, Input } from "@/components/admin/ui";
import { apiErrorText } from "@/components/password-login-form";
import { useAdmin } from "@/lib/admin/context";
import { ApiError } from "@/lib/api";

/** Admin and driver portals: change your own password. */
export function ChangePasswordCard() {
  const { t, request } = useAdmin();
  const a = t.auth;
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [done, setDone] = useState(false);

  async function save() {
    setDone(false);
    if (next !== confirm) {
      setErrors({ confirm: a.passwordMismatch });
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      await request("/auth/password/", { method: "POST", body: { current_password: current, new_password: next } });
      setCurrent("");
      setNext("");
      setConfirm("");
      setDone(true);
    } catch (err) {
      if (err instanceof ApiError) {
        const field = (key: string) => (err.data[key] as string[] | undefined)?.join(" ");
        const current_password = field("current_password");
        const new_password = field("new_password");
        setErrors(
          current_password || new_password
            ? { current: current_password ?? "", next: new_password ?? "" }
            : { form: apiErrorText(err, a.genericError) },
        );
      } else {
        setErrors({ form: a.genericError });
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={a.changePassword}>
      <form
        className="flex max-w-sm flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <Field label={a.currentPassword} error={errors.current || undefined}>
          <Input type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
        </Field>
        <Field label={a.newPassword} hint={a.newPasswordHint} error={errors.next || undefined}>
          <Input type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} required />
        </Field>
        <Field label={a.confirmPassword} error={errors.confirm}>
          <Input type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required />
        </Field>
        {errors.form && <Alert>{errors.form}</Alert>}
        {done && <Alert tone="green">{a.passwordChanged}</Alert>}
        <div>
          <Button type="submit" disabled={busy}>
            {a.changePassword}
          </Button>
        </div>
      </form>
    </Card>
  );
}
