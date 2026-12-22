"use client";

import { accountDate } from "@/lib/dates";

import Link from "next/link";

import { Proof, reauth } from "@/components/proof";
import { useState, useEffect } from "react";
import { Clock3, KeyRound, Mail, Monitor, ShieldCheck } from "lucide-react";
import { ContentState, Button, Input, Select, Badge } from "@zeroone-delivery/ui";
import { ApiError } from "@zeroone-delivery/api-client";
import { useReveal } from "@/components/one-time";
import { useAccount } from "@/components/session";
import { PrivatePage, Activity, field, submit, useResource } from "@/components/private-page";
import { request, type Model } from "@/lib/api";

const read = (signal: AbortSignal) => request("get", "/api/security", { signal });
type SecurityProps = Pick<ReturnType<typeof useResource<Model["Security"]>>, "run" | "opts"> & {
  data: Model["Security"];
  resetSetup: () => void;
};

function EmailPanel({ run, opts, data, resetSetup }: SecurityProps) {
  const { t, features } = useAccount();
  const { email, twoFactor } = data;
  const [emailChange, setEmailChange] = useState(false);
  if (features?.accountEmail === false) return null;
  return (
    <section className="card panel">
      <h2>
        <Mail />
        {t.email}
      </h2>
      <p>{email ?? t.emailHint}</p>
      {data.pendingEmail && !emailChange ? (
        <form
          method="post"
          onSubmit={submit(
            (fields, form) =>
              void run(async () => {
                await request("post", "/api/security/email/confirm", opts, {
                  code: field(fields, "code").trim(),
                });
                resetSetup();
              }, form),
          )}
        >
          <strong>{data.pendingEmail}</strong>
          <p>{data.localMail ? t.sent : t.sentByEmail}</p>
          <Input
            name="code"
            label={t.emailCode}
            required
            autoComplete="one-time-code"
            spellCheck={false}
          />
          <div className="row">
            <Button type="submit">{t.verify}</Button>
            <Button variant="ghost" onClick={() => setEmailChange(true)}>
              {t.edit}
            </Button>
          </div>
        </form>
      ) : (
        <form
          method="post"
          onSubmit={submit(
            (fields, form) =>
              void run(async () => {
                const values = reauth(fields);
                if (field(fields, "address")) {
                  await request("post", "/api/security/email/start", opts, {
                    ...values,
                    address: field(fields, "address").trim(),
                  });
                  setEmailChange(false);
                } else if (email) {
                  await request("post", "/api/security/email/remove", opts, values);
                  resetSetup();
                }
              }, form),
          )}
        >
          {(!email || emailChange) && (
            <Input
              name="address"
              type="email"
              required
              label={t.email}
              autoComplete="email"
              maxLength={254}
            />
          )}
          <Proof factor={twoFactor} />
          <div className="row">
            {email && !emailChange ? (
              <>
                <Button variant="secondary" onClick={() => setEmailChange(true)}>
                  {t.edit}
                </Button>
                <Button type="submit" variant="ghost">
                  {t.unlink}
                </Button>
              </>
            ) : (
              <>
                <Button type="submit">{t.sendCode}</Button>
                {emailChange && (
                  <Button variant="ghost" onClick={() => setEmailChange(false)}>
                    {t.cancel}
                  </Button>
                )}
              </>
            )}
          </div>
        </form>
      )}
    </section>
  );
}

function PasswordPanel({ run, opts, data, resetSetup }: SecurityProps) {
  const { t } = useAccount();
  const { twoFactor } = data;
  return (
    <section className="card panel">
      <h2>
        <KeyRound />
        {t.changePassword}
      </h2>
      <p>{t.securityNote}</p>
      <form
        method="post"
        onSubmit={submit(
          (fields, form) =>
            void run(async () => {
              const newPassword = field(fields, "newPassword");
              if (newPassword.normalize("NFC") !== field(fields, "confirm").normalize("NFC"))
                throw new ApiError("password.mismatch");
              await request("post", "/api/security/password", opts, {
                ...reauth(fields),
                newPassword,
              });
              resetSetup();
            }, form),
        )}
      >
        <Proof factor={twoFactor} />
        <Input
          type="password"
          name="newPassword"
          required
          autoComplete="new-password"
          label={t.newPassword}
          description={t.passwordHint}
          maxLength={512}
        />
        <Input
          type="password"
          name="confirm"
          required
          autoComplete="new-password"
          label={t.confirm}
          maxLength={512}
        />
        <Button type="submit" variant="secondary">
          {t.changePassword}
        </Button>
      </form>
    </section>
  );
}

function Devices({ run, opts, data }: SecurityProps) {
  const { t, locale } = useAccount();
  const date = accountDate(locale, data.timezone);
  return (
    <section className="card panel">
      <h2>
        <Monitor />
        {t.devices}
      </h2>
      {data.devices.map((d) => (
        <div key={d.id} className="item">
          <div>
            <strong>{d.browser}</strong>
            <p>{date.format(new Date(d.lastSeen))}</p>
          </div>
          {d.current ? (
            <Badge variant="success">{t.currentDevice}</Badge>
          ) : (
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                void run(() => request("post", "/api/security/devices/revoke", opts, { deviceId: d.id }))
              }
            >
              {t.signOut}
            </Button>
          )}
        </div>
      ))}
      {data.devices.length > 1 && (
        <Button
          variant="secondary"
          onClick={() =>
            void run(() => request("post", "/api/security/devices/revoke", opts, { deviceId: null }))
          }
        >
          {t.revokeOthers}
        </Button>
      )}
    </section>
  );
}

function Settings() {
  const { t, refresh } = useAccount();
  const { data, busy, notice, opts, run } = useResource(read);
  const [setup, setSetup] = useState<Model["Setup"] | null>(null);
  const reveal = useReveal();
  const [zones, setZones] = useState<string[]>([]);
  useEffect(() => {
    setZones(Intl.supportedValuesOf("timeZone"));
  }, []);
  if (!data) return notice ?? <ContentState state="loading" title={t.loading} />;
  const { twoFactor } = data;
  const props = { run, opts, data, resetSetup: () => setSetup(null) };
  return (
    <>
      {notice}
      <p>{t.securityHint}</p>
      <fieldset disabled={busy} className="settings-grid">
        <div className="card-stack">
          <section className="card panel">
            <h2>
              <ShieldCheck />
              {t.authenticator}
            </h2>
            {twoFactor ? (
              <>
                <div className="item">
                  <Badge variant="success">{t.enabled}</Badge>
                  <span>
                    {t.remaining} · {data.remaining}
                  </span>
                </div>
                <details>
                  <summary>{t.disable}</summary>
                  <form
                    method="post"
                    onSubmit={submit(
                      (fields, form) =>
                        void run(
                          () => request("post", "/api/security/totp/disable", opts, reauth(fields)),
                          form,
                        ),
                    )}
                  >
                    <Proof factor />
                    <Button type="submit" variant="danger">
                      {t.disable}
                    </Button>
                  </form>
                </details>
              </>
            ) : setup ? (
              <form
                method="post"
                onSubmit={submit(
                  (fields, form) =>
                    void run(async () => {
                      const next = await request("post", "/api/security/totp/confirm", opts, {
                        code: field(fields, "code").trim(),
                      });
                      reveal({ codes: next.codes });
                      setSetup(null);
                    }, form),
                )}
              >
                <p>{t.scan}</p>
                <img
                  className="otp-qr"
                  src={setup.image}
                  alt={t.authenticator}
                  width="212"
                  height="212"
                />
                <code className="manual-key">{setup.secret}</code>
                <Input
                  label={t.otp}
                  inputMode="numeric"
                  name="code"
                  autoComplete="one-time-code"
                  required
                  pattern="[0-9]{6}"
                />
                <div className="row">
                  <Button type="submit">{t.verify}</Button>
                  <Button variant="secondary" onClick={() => setSetup(null)}>
                    {t.cancel}
                  </Button>
                </div>
              </form>
            ) : (
              <>
                <p>{t.factorHint}</p>
                <form
                  method="post"
                  onSubmit={submit(
                    (fields, form) =>
                      void run(async () => {
                        setSetup(
                          await request("post", "/api/security/totp/start", opts, reauth(fields)),
                        );
                      }, form),
                  )}
                >
                  <Proof factor={false} />
                  <Button type="submit">{t.setup}</Button>
                </form>
              </>
            )}
          </section>
          <PasswordPanel {...props} />{" "}
        </div>
        <div className="card-stack">
          <EmailPanel {...props} />{" "}
          <section className="card panel">
            <h2>
              <Clock3 />
              {t.timezone}
            </h2>
            <Select
              aria-label={t.timezone}
              value={data.timezone}
              onChange={(e) => {
                const timezone = e.target.value;
                void run(async () => {
                  await request("post", "/api/security/timezone", opts, { timezone, version: data.version });
                  refresh();
                });
              }}
            >
              {[...new Set(["UTC", "Europe/Kyiv", data.timezone, ...zones])].map((zone) => (
                <option key={zone} value={zone}>
                  {zone}
                </option>
              ))}
            </Select>
          </section>
          <Devices {...props} /> <Activity events={data.audit} timezone={data.timezone} />
        </div>
      </fieldset>
    </>
  );
}

export default function SecurityPage() {
  const { t, features } = useAccount();
  return (
    <PrivatePage title={t.security}>
      {(features?.google || features?.telegram) && (
        <Link className="kit-link integrations-link" href="/integrations">
          {t.externalLogin} ↗
        </Link>
      )}
      <Settings />
    </PrivatePage>
  );
}
