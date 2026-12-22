"use client";

import { useRef, useState, type FormEvent } from "react";
import { LanguageChoice } from "@/components/preferences-toolbar";
import { PrivatePage, useResource } from "@/components/private-page";
import { FilePicker } from "@/components/file-picker";
import { request } from "@/lib/api";
import { upload, imageAccept, contentUrl } from "@/lib/uploads";
import { Check, Moon, Sun, UserRound, Palette } from "lucide-react";
import { Avatar, Button, Input, SegmentedControl } from "@zeroone-delivery/ui";
import { themes } from "@/lib/i18n";
import { Orbit } from "@/components/brand";
import { useAccount } from "@/components/session";
import type { Profile } from "@/lib/api";

function Details({ user }: { user: Profile }) {
  const { busy, t, update } = useAccount();
  const [draft, setDraft] = useState<{ value: string; original: string } | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const [invalid, setInvalid] = useState(false);
  const name = draft?.value ?? user.displayName;
  const conflict = !!draft && draft.original !== user.displayName;
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (conflict || busy || !draft) return;
    if (!name.trim()) {
      setInvalid(true);
      input.current?.focus();
      return;
    }
    if (await update({ displayName: name.trim() })) {
      setDraft(null);
      setSaved(name.trim());
    }
  }
  return (
    <form className="card details" method="post" onSubmit={submit}>
      <h2>
        <UserRound />
        {t.profile}
      </h2>
      <Input label={t.username} value={user.username} readOnly description={t.lockedName} />
      <Input
        ref={input}
        label={t.displayName}
        name="displayName"
        value={name}
        onChange={(e) => {
          const value = e.target.value;
          setDraft(
            value === user.displayName ? null : { value, original: draft?.original ?? user.displayName },
          );
          setSaved(null);
          setInvalid(false);
        }}
        description={t.editHint}
        maxLength={80}
        disabled={busy}
        error={conflict ? t.conflict : invalid ? t.invalidName : undefined}
      />
      <div className="actions">
        {conflict ? (
          <Button
            type="button"
            onClick={() => {
              setDraft(null);
              setInvalid(false);
            }}
          >
            {t.reload}
          </Button>
        ) : (
          <Button type="submit" disabled={busy || !draft}>
            {t.save}
          </Button>
        )}
        {saved === user.displayName && (
          <span role="status">
            <Check size={16} />
            {t.saved}
          </span>
        )}
      </div>
    </form>
  );
}

const readAvatar = (signal: AbortSignal) => request("get", "/api/avatar", { signal });

function Identity({ user }: { user: Profile }) {
  const { t, busy, features } = useAccount();
  const photo = useResource(readAvatar, 30000, !!features?.storage);
  const version = features?.storage && photo.data?.versionId;
  return (
    <aside className="card identity">
      <div className="cover">
        <Orbit />
      </div>
      <div className="avatar" aria-hidden="true">
        <Avatar
          name={user.displayName}
          size="lg"
          image={
            version ? <img crossOrigin="use-credentials" src={contentUrl(version, true)} width={72} height={72} alt="" /> : undefined
          }
        />
      </div>
      <h2>{user.displayName}</h2>
      <p>@{user.username}</p>
      {features?.storage && (
        <div className="avatar-controls">
          {photo.notice}
          {photo.data && (
            <FilePicker
              label={t.changeAvatar}
              accept={imageAccept}
              disabled={photo.busy || busy}
              onFile={(file) => {
                const current = photo.data;
                if (current)
                  void photo.run(() =>
                    upload(file, { workspaceId: current.workspaceId, avatar: true }, photo.opts),
                  );
              }}
            />
          )}
          {version && (
            <button
              type="button"
              disabled={photo.busy || busy}
              onClick={() =>
                void photo.run(() => request("post", "/api/avatar", photo.opts, { versionId: null }))
              }
            >
              {t.removeAvatar}
            </button>
          )}
        </div>
      )}
    </aside>
  );
}

export default function Account() {
  const { t, session, busy, theme, locale, update } = useAccount();
  const user = session?.user;
  return (
    <PrivatePage title={t.account}>
      {user && (
        <div className="profile-grid">
          <Identity user={user} />
          <div className="card-stack">
            <Details key={user.username} user={user} />
            <section className="card details">
              <h2>
                <Palette />
                {t.appearance}
              </h2>
              <p>{t.prefsHint}</p>
              <LanguageChoice
                locale={locale}
                busy={busy}
                className="pref-choice"
                onChange={(locale) => void update({ locale })}
              />
              <SegmentedControl
                className="pref-choice"
                label={t.theme}
                value={theme}
                disabled={busy}
                options={themes.map((value) => ({
                  value,
                  label: (
                    <>
                      {value === "light" ? <Sun size={17} /> : <Moon size={17} />}
                      {t[value]}
                    </>
                  ),
                }))}
                onValueChange={(value) => {
                  const theme = themes.find((item) => value === item);
                  if (theme) void update({ theme });
                }}
              />
            </section>
          </div>
        </div>
      )}
    </PrivatePage>
  );
}
