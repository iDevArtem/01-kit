"use client";

import { accountDate } from "@/lib/dates";

import { useState, useCallback } from "react";
import Link from "next/link";
import { Bell, Check, SlidersHorizontal } from "lucide-react";
import { ContentState, Button, Switch } from "@zeroone-delivery/ui";
import { PrivatePage, useResource } from "@/components/private-page";
import { useAccount } from "@/components/session";
import { request } from "@/lib/api";

function Inbox() {
  const { t, locale, features, session } = useAccount();
  const [before, setBefore] = useState<string | null>(null);
  const read = useCallback(
    (signal: AbortSignal) => request("get", "/api/notifications", { signal, query: { before } }),
    [before],
  );
  const { data, busy, notice, run, opts } = useResource(read);
  if (!data) return notice ?? <ContentState state="loading" title={t.loading} />;
  const date = accountDate(locale, session?.user?.timezone);
  const mark = (id: string | null) =>
    void run(() => request("post", "/api/notifications/read", opts, { id }));
  const channels = (patch: { inApp?: boolean; emailEnabled?: boolean }) =>
    void run(() => request("post", "/api/notifications/channels", opts, { revision: data.revision, ...patch }));
  return (
    <>
      {notice}
      <div className="project-layout inbox-layout">
        <section className="card panel channels">
          <h2>
            <SlidersHorizontal />
            {t.channels}
          </h2>
          <Switch
            label={t.inApp}
            checked={data.inApp}
            disabled={busy}
            onChange={(e) => channels({ inApp: e.target.checked })}
          />
          {features?.accountEmail !== false && <Switch
            label={t.email}
            checked={data.emailEnabled}
            disabled={busy || !data.verified}
            onChange={(e) => channels({ emailEnabled: e.target.checked })}
          />}
          {features?.telegramDelivery && (
            <>
              <Switch
                label="Telegram"
                checked={data.telegramEnabled}
                disabled={busy || !data.telegramReady}
                onChange={(e) => {
                  const enabled = e.target.checked;
                  void run(() => request("post", "/api/notifications/telegram", opts, { enabled, revision: data.revision }));
                }}
              />
              {!data.telegramReady && (
                <Link className="kit-link" href="/integrations">
                  {t.chatHint}
                </Link>
              )}
            </>
          )}
          {features?.accountEmail !== false && (data.verified ? (
            <p>{data.localMail ? t.localMail : t.externalMail}</p>
          ) : (
            <Link className="kit-link" href="/security">
              {t.verifyForMail}
            </Link>
          ))}
        </section>
        <section className="card panel">
          <h2>
            <Bell />
            {t.unread} · {data.unread}
          </h2>
          {!!data.unread && (
            <Button variant="secondary" disabled={busy} size="sm" onClick={() => mark(null)}>
              {t.readAll}
            </Button>
          )}
          {!data.items.length && <ContentState state="empty" title={t.emptyInbox} />}
          {data.items.map((message) => (
            <div className="item" key={message.id}>
              <div>
                {message.read ? (
                  <p>{message.text}</p>
                ) : (
                  <strong className="unseen">{message.text}</strong>
                )}
                <p>
                  <time dateTime={message.createdAt}>{date.format(new Date(message.createdAt))}</time>
                </p>
              </div>
              {!message.read && (
                <Button
                  variant="ghost"
                  size="sm"
                  leadingIcon={<Check size={15} />}
                  disabled={busy}
                  onClick={() => mark(message.id)}
                >
                  {t.markRead}
                </Button>
              )}
            </div>
          ))}
          <div className="row pagination">
            {before && (
              <Button size="sm" variant="secondary" disabled={busy} onClick={() => setBefore(null)}>
                {t.newest}
              </Button>
            )}
            {data.older && (
              <Button
                size="sm"
                variant="secondary"
                disabled={busy}
                onClick={() => setBefore(data.older)}
              >
                {t.older}
              </Button>
            )}
          </div>
        </section>
      </div>
    </>
  );
}

export default function Notifications() {
  const { t, features } = useAccount();
  return (
    <PrivatePage enabled={!!features?.notifications} title={t.notifications}>
      <Inbox />
    </PrivatePage>
  );
}
