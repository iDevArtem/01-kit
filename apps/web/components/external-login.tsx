"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Button, Input } from "@zeroone-delivery/ui";
import { ApiError } from "@zeroone-delivery/api-client";
import { request, type Model } from "@/lib/api";
import { errorText } from "@/lib/i18n";
import { useAccount } from "./session";
import { submit, field } from "./private-page";

export const providers = ["google", "telegram"] as const;
export const providerNames = { google: "Google", telegram: "Telegram" };

export function ExternalLogin({ callback = false, locked, onBusy }: {
  callback?: boolean;
  locked?: boolean;
  onBusy?: (value: boolean) => void;
}) {
  const { features, session, t, signedIn } = useAccount();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [ticket, setTicket] = useState<string | null>(null);
  const [mini, setMini] = useState("");
  const started = useRef(false);
  const csrf = session?.csrfToken;
  const opts = { csrf };

  async function signIn(grant: string, factor?: string) {
    const next = await request("post", "/api/external/login", opts, { ticket: grant, factor });
    setTicket(null);
    signedIn(next);
    window.location.replace("/account");
  }
  async function finish(result: Model["ExternalResult"]) {
    if (result.linked) {
      window.location.replace("/integrations");
      return;
    }
    if (!result.ticket) throw new ApiError("external.invalid");
    if (result.twoFactor) setTicket(result.ticket);
    else await signIn(result.ticket);
  }
  async function run(action: () => Promise<void>) {
    if (busy || locked) return;
    onBusy?.(true);
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
      onBusy?.(false);
    }
  }
  useEffect(() => {
    if (!features || !csrf || started.current) return;
    started.current = true;
    if (callback) {
      const query = new URLSearchParams(window.location.search);
      window.history.replaceState(window.history.state, "", "/auth/return");
      const state = query.get("state"),
        code = query.get("code");
      if (
        !state ||
        !code ||
        query.has("error") ||
        query.getAll("state").length !== 1 ||
        query.getAll("code").length !== 1
      ) {
        setError(new ApiError("external.invalid"));
        return;
      }
      void run(async () =>
        finish(await request("post", "/api/external/finish", { csrf }, { state, code })),
      );
    } else if (features.miniApp) {
      const fragment = new URLSearchParams(window.location.hash.slice(1));
      const initData = fragment.get("tgWebAppData");
      if (initData) {
        window.history.replaceState(window.history.state, "", window.location.pathname);
        setMini(initData);
      }
    }
  }, [features, csrf, callback]);

  if (!callback && !features?.google && !features?.telegram) return null;
  return (
    <div className="external-login">
      {error != null && (
        <p role="alert" className="inline-error">
          {errorText(error, t)}
        </p>
      )}
      {ticket ? (
        <form
          method="post"
          onSubmit={submit((fields) => void run(() => signIn(ticket, field(fields, "factor").trim())))}
        >
          <Input required label={t.factor} name="factor" autoComplete="one-time-code" maxLength={64} />
          <Button type="submit" disabled={locked || busy}>
            {t.login}
          </Button>
        </form>
      ) : callback ? (
        <>{!error && <p role="status">{t.loading}</p>}</>
      ) : (
        <>
          {mini && (
            <Button
              disabled={locked || busy || !csrf}
              onClick={() =>
                void run(async () =>
                  finish(await request("post", "/api/external/mini", opts, { initData: mini })),
                )
              }
            >
              {t.miniLogin}
            </Button>
          )}
          <div className="provider-buttons">
            {providers
              .filter((p) => features?.[p])
              .map((provider) => (
                <Button
                  key={provider}
                  type="button"
                  variant="secondary"
                  disabled={locked || busy || !csrf}
                  onClick={() =>
                    void run(async () => {
                      const r = await request("post", "/api/external/start", opts, { provider });
                      window.location.assign(r.authorizationUrl);
                    })
                  }
                >
                  {providerNames[provider]}
                </Button>
              ))}
          </div>
          <p>{t.linkedHint}</p>
        </>
      )}
      {callback && (
        <Link className="kit-link" href={session?.user ? "/integrations" : "/"}>
          {session?.user ? t.integrations : t.back}
        </Link>
      )}
    </div>
  );
}
