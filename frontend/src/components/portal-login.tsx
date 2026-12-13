"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { OtpLoginForm } from "@/components/otp-login-form";
import type { Me } from "@/lib/api";
import { fill, type Dictionary } from "@/lib/i18n";

/** Login screen. With `next`, goes there after login; otherwise shows who is logged in. */
export function PortalLogin(props: {
  title: string;
  t: Dictionary["auth"];
  locale: string;
  portal: "site" | "staff";
  next?: string;
}) {
  const router = useRouter();
  const [user, setUser] = useState<Me | null>(null);

  function onSuccess(me: Me) {
    if (props.next) router.push(props.next);
    else setUser(me);
  }

  return (
    <div className="flex flex-col items-center gap-6">
      <h1 className="text-2xl font-semibold">{props.title}</h1>
      {user ? (
        <p>{fill(props.t.loggedInAs, { phone: user.phone })}</p>
      ) : (
        <OtpLoginForm t={props.t} locale={props.locale} portal={props.portal} onSuccess={onSuccess} />
      )}
    </div>
  );
}
