"use client";

import { testChannel } from "@/lib/pending";
import { accountDate } from "@/lib/dates";

import { useState } from "react";
import { KeyRound, Send, Link2, ShieldCheck } from "lucide-react";
import { ContentState, Input, Button, Checkbox } from "@zeroone-delivery/ui";
import { request, type Model } from "@/lib/api";
import { useReveal } from "./one-time";
import { useAccount } from "./session";
import { ConfirmAction } from "./confirm-action";
import { Proof, reauth } from "./proof";
import { submit, field, useResource } from "./private-page";
import { providers, providerNames } from "./external-login";

const readExternal = (signal: AbortSignal) => request("get", "/api/external", { signal });
const readKeys = (signal: AbortSignal) => request("get", "/api/keys", { signal });
const readBot = (signal: AbortSignal) => request("get", "/api/bots", { signal });
const requestId = () => crypto.randomUUID().replaceAll("-", "");

export function Linked({ factor }: { factor: boolean }) {
  const { features, t } = useAccount();
  const { data, run, notice, opts, busy } = useResource(readExternal);
  return (
    <section className="card panel">
      <h2>
        <Link2 />
        {t.externalLogin}
      </h2>
      <p>{t.linkHint}</p>
      {notice}
      {data &&
        providers
          .filter((p) => features?.[p])
          .map((provider) => {
            const stale = data.reconnect?.includes(provider);
            const linked = stale || data.providers.includes(provider);
            return (
              <details key={provider + String(linked)} className="provider-action">
                <summary>
                  {providerNames[provider]} · {stale ? t.reconnect : linked ? t.unlinkProvider : t.linkProvider}
                </summary>
                <form
                  method="post"
                  onSubmit={submit(
                    (fields, form) =>
                      void run(async () => {
                        const body = { provider, ...reauth(fields) };
                        if (linked) await request("post", "/api/external/unlink", opts, body);
                        else {
                          const r = await request("post", "/api/external/link", opts, body);
                          window.location.assign(r.authorizationUrl);
                        }
                      }, form),
                  )}
                >
                  <Proof factor={factor} />
                  <Button disabled={busy} type="submit" variant={linked ? "danger" : "primary"}>
                    {linked ? t.unlinkProvider : t.linkProvider} · {providerNames[provider]}
                  </Button>
                </form>
              </details>
            );
          })}
    </section>
  );
}

type Manager = { factor: boolean; workspaceId: string; projectId: string | null };

export function Keys({ factor, workspaceId, projectId }: Manager) {
  const { t, features, locale, session } = useAccount();
  const { data, notice, busy, opts, run } = useResource(readKeys);
  const reveal = useReveal();
  const [creating, setCreating] = useState<string | null>(null);
  if (!data || data.workspaceId !== workspaceId || data.projectId !== projectId)
    return notice ?? <ContentState state="loading" title={t.loading} />;
  const date = accountDate(locale, session?.user?.timezone, false);
  return (
    <section className="card panel client-keys">
      <h2>
        <KeyRound />
        {t.apiKeys}
      </h2>
      <p>{t.keyHint}</p>
      {notice}
      {creating ? (
        <form
          method="post"
          onSubmit={submit(
            (fields, form) =>
              void run(async () => {
                const scopes: Model["Scope"][] = [];
                if (fields.has("context")) scopes.push("context:read");
                if (fields.has("files")) scopes.push("files:read");
                const result = await request("post", "/api/keys", opts, {
                  name: field(fields, "name"),
                  days: Number(field(fields, "days")),
                  scopes,
                  requestId: creating,
                  workspaceId,
                  projectId,
                  ...reauth(fields),
                });
                reveal({ issued: result });
                setCreating(null);
              }, form),
          )}
        >
          <Input label={t.keyName} name="name" maxLength={80} required />
          <Input label={t.days} name="days" type="number" required min={1} max={365} defaultValue={30} />
          <fieldset>
            <legend>{t.scopes}</legend>
            <Checkbox label={t.readContext} name="context" defaultChecked />
            {features?.storage && <Checkbox label={t.readFiles} name="files" />}
          </fieldset>
          <Proof factor={factor} />
          <div className="row">
            <Button type="submit" disabled={busy}>
              {t.issueKey}
            </Button>
            <Button type="button" variant="secondary" disabled={busy} onClick={() => setCreating(null)}>
              {t.cancel}
            </Button>
          </div>
        </form>
      ) : (
        <Button onClick={() => setCreating(requestId())} disabled={busy}>
          {t.issueKey}
        </Button>
      )}
      {!data.keys.length && !creating && <ContentState state="empty" title={t.noKeys} />}
      {data.keys.map((k) => {
        const ref = { id: k.id, generation: k.generation };
        const expired = Date.parse(k.expiresAt) <= Date.now();
        return (
          <article key={k.id + k.generation} className="key-line">
            <strong>{k.name}</strong>
            <p>
              <code>{k.prefix}…</code> · {k.scopes.join(" · ")}
            </p>
            <p>
              {k.revoked
                ? t.keyRevoked
                : expired
                  ? t.keyExpired
                  : t.expires + " " + date.format(new Date(k.expiresAt))}
            </p>
            {!k.revoked && !expired && !creating && (
              <>
                <details>
                  <summary>{t.rotateKey}</summary>
                  <form
                    method="post"
                    onSubmit={submit(
                      (fields, form) =>
                        void run(async () => {
                          const result = await request("post", "/api/keys/rotate", opts, {
                            ...ref,
                            ...reauth(fields),
                          });
                          reveal({ issued: result });
                        }, form),
                    )}
                  >
                    <p>{t.rotateHint}</p>
                    <Proof factor={factor} />
                    <Button type="submit" disabled={busy}>
                      {t.rotateKey}
                    </Button>
                  </form>
                </details>
                <ConfirmAction revision={ref.generation} label={t.revoke} disabled={busy} className="danger-link"
                  message={t.revoke + " · " + k.name + "?"}
                  onConfirm={() => void run(() => request("post", "/api/keys/revoke", opts, ref))} />
              </>
            )}
          </article>
        );
      })}
    </section>
  );
}

export function Bot({ workspaceId, factor }: Manager) {
  const { t } = useAccount();
  const { data, notice, busy, run, opts } = useResource(readBot);
  if (!data || data.workspaceId !== workspaceId) return notice ?? <ContentState state="loading" title={t.loading} />;
  const ref = { workspaceId, revision: data.revision };
  return (
    <section className="card panel">
      <h2>
        <Send />
        {t.channelBot}
      </h2>
      <p>{t.botHint}</p>
      {notice}
      {data.channel && (
        <>
          <div className="item">
            <strong>{data.label}</strong>
            <code>{data.channel}</code>
          </div>
          <div className="row bot-actions">
            <Button
              size="sm"
              variant="secondary"
              disabled={busy}
              onClick={() => void run(() => request("post", "/api/bots/check", opts, ref))}
            >
              <ShieldCheck size={16} />
              {t.checkBot}
            </Button>
            <ConfirmAction revision={ref.revision} label={t.testBot} variant="secondary" disabled={busy}
              destructive={false} message={t.sendWarning + " " + data.label + "?"}
              onConfirm={() => void run(() =>
                testChannel({ ...opts, ...ref, username: data.username }, (requestId) =>
                  request("post", "/api/bots/test", opts, { ...ref, requestId }),
                ),
              )} />
            <ConfirmAction revision={ref.revision} label={t.disconnectBot} className="danger-link" disabled={busy}
              message={t.disconnectBot + " · " + data.label + "?"}
              onConfirm={() => void run(() => request("post", "/api/bots/disconnect", opts, ref))} />
          </div>
        </>
      )}
      <details key={ref.revision}>
        <summary>{data.channel ? t.rotateBot : t.connectBot}</summary>
        <form
          method="post"
          onSubmit={submit(
            (fields, form) =>
              void run(
                () =>
                  request("post", "/api/bots", opts, {
                    ...ref,
                    ...reauth(fields),
                    token: field(fields, "token").trim(),
                    channel: field(fields, "channel").trim(),
                  }),
                form,
              ),
          )}
        >
          <Input
            required
            label={t.channelName}
            name="channel"
            readOnly={!!data.channel}
            defaultValue={data.channel ?? ""}
            maxLength={65}
          />
          <Input
            required
            type="password"
            autoComplete="off"
            label={t.botToken}
            name="token"
            maxLength={128}
          />
          <Proof factor={factor} />
          <Button type="submit" disabled={busy}>
            {data.channel ? t.rotateBot : t.connectBot}
          </Button>
        </form>
      </details>
    </section>
  );
}
