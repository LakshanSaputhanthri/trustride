"use client";

import { useState } from "react";

import { OtpLoginForm } from "@/components/otp-login-form";
import type { AuthResponse } from "@/lib/api";
import { fill, type Dictionary } from "@/lib/i18n";

/** Login screen shared by the site (customers) and the admin/driver portals (staff). */
export function PortalLogin(props: {
  title: string;
  t: Dictionary["auth"];
  locale: string;
  portal: "site" | "staff";
  area: string;
  tenant?: string;
}) {
  const [auth, setAuth] = useState<AuthResponse | null>(null);

  return (
    <div className="flex flex-col items-center gap-6">
      <h1 className="text-2xl font-semibold">{props.title}</h1>
      {auth ? (
        <div className="text-center">
          <p>{fill(props.t.loggedInAs, { phone: auth.user.phone })}</p>
          {auth.user.memberships.length > 0 && (
            <ul className="mt-3 text-sm text-zinc-600">
              {auth.user.memberships.map((m) => (
                <li key={m.company_slug}>
                  {m.company_name} · {m.role}
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : (
        <OtpLoginForm {...props} onSuccess={setAuth} />
      )}
    </div>
  );
}
