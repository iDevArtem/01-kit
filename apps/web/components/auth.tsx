"use client";

import { ExternalLogin } from "./external-login";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Copy as CopyIcon,
  Eye,
  EyeOff,
  KeyRound,
  LockKeyhole,
  UserRound,
} from "lucide-react";
import { Button, Checkbox, Input } from "@zeroone-delivery/ui";
import { ApiError } from "@zeroone-delivery/api-client";
import { request } from "@/lib/api";
import { errorText, type Copy } from "@/lib/i18n";
import { slug, name as productName } from "@/lib/product";
import { validate, type Mode } from "@/lib/validation";
import { Brand, KitLink, Orbit, Toolbar } from "./brand";
import { useAccount } from "./session";

function RecoveryCode({ code, replaced }: { code: string; replaced: boolean }) {
  const { t } = useAccount();
  const router = useRouter();
  const [saved, setSaved] = useState(false);
  const [copy, setCopy] = useState<"copied" | "copyFailed" | null>(null);
  useEffect(() => {
    if (saved) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = true;
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [saved]);
  async function copyCode() {
    try {
      await navigator.clipboard.writeText(code);
      setCopy("copied");
    } catch {
      setCopy("copyFailed");
    }
  }
  return (
    <div className="auth-content">
      <h1
        tabIndex={-1}
        ref={(el) => {
          if (el && document.activeElement === document.body) el.focus();
        }}
      >
        {t.keep}
      </h1>
      <p>{replaced ? t.replaced : t.keepHint}</p>
      <div className="code-box">
        <code dir="ltr">{code}</code>
        <button className="icon" title={t.copy} aria-label={t.copy} onClick={copyCode}>
          {copy === "copied" ? <Check size={19} /> : <CopyIcon size={19} />}
        </button>
      </div>
      {copy && <p role="status">{t[copy]}</p>}
      <Checkbox label={t.savedCode} checked={saved} onChange={(e) => setSaved(e.target.checked)} />
      <Button
        className="submit"
        disabled={!saved}
        onClick={() => router.replace("/account")}
        trailingIcon={<ArrowRight size={18} />}
      >
        {t.go}
      </Button>
    </div>
  );
}

export function Auth({ mode, onBusy, standalone = false }: {
  mode: Mode;
  onBusy?: (pending: boolean) => void;
  standalone?: boolean;
}) {
  const { t, theme, locale, session, signedIn, features, refresh, sessionError } = useAccount();
  const router = useRouter();
  const [issued, setIssued] = useState<{ csrf: string; code: string } | null>(null);
  const codeToShow = issued && session?.user && session.csrfToken === issued.csrf ? issued.code : null;
  const [visible, setVisible] = useState(false);
  const [pending, setPending] = useState(false);
  const [invalid, setInvalid] = useState<keyof Copy | null>(null);
  const [field, setField] = useState("");
  const [externalBusy, setExternalBusy] = useState(false);
  function validation(name: string) {
    return {
      "aria-invalid": invalid && field === name ? true : undefined,
      "aria-describedby": invalid && field === name ? "auth-error" : undefined,
    };
  }
  const [challenge, setChallenge] = useState(false);
  const closed = session?.registration === "closed";
  const [failure, setFailure] = useState<unknown>(null);
  const login = mode === "login",
    recover = mode === "recover";
  useEffect(() => {
    if (issued && !codeToShow) setIssued(null);
    if (session?.user && !codeToShow) router.replace("/account");
  }, [session, issued, codeToShow, router]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!session || pending || externalBusy || session.user) return;
    const form = new FormData(e.currentTarget);
    function rejectField(input: HTMLInputElement, message: keyof Copy) {
      setInvalid(message);
      setFailure(null);
      setField(input.name);
      input.focus();
    }
    for (const input of e.currentTarget.querySelectorAll<HTMLInputElement>("input[aria-required=true]")) {
      const raw = input.name === "password" || input.name === "confirm";
      if (!(raw ? input.value : input.value.trim())) return rejectField(input, "required");
    }
    const username = String(form.get("username") ?? "").trim();
    const factor = String(form.get("factor") ?? "").trim() || null;
    const signupCode = String(form.get("signupCode") ?? "").trim() || null;
    const password = String(form.get("password") ?? "");
    const code = String(form.get("code") ?? "").trim();
    const issue = validate(mode, username, password, String(form.get("confirm") ?? ""), code);
    setInvalid(issue);
    setFailure(null);
    if (issue) {
      const name = issue === "weak" ? "password" : issue === "mismatch" ? "confirm" : "username";
      const input = e.currentTarget.elements.namedItem(name);
      if (input instanceof HTMLInputElement) rejectField(input, issue);
      return;
    }
    onBusy?.(true);
    setPending(true);
    try {
      const opts = { csrf: session.csrfToken };
      if (login) {
        signedIn(await request("post", "/api/auth/login", opts, { username, password, factor }));
      } else {
        const next = recover
          ? await request("post", "/api/auth/recover", opts, { username, password, code, factor })
          : await request("post", "/api/auth/register", opts, {
              username,
              password,
              locale,
              theme,
              signupCode,
            });
        setIssued({ csrf: next.csrfToken, code: next.recoveryCode });
        signedIn(next);
      }
    } catch (err) {
      if (err instanceof ApiError && err.code === "factor.required") setChallenge(true);
      setFailure(err);
    } finally {
      setPending(false);
      onBusy?.(false);
    }
  }
  const stale =
    failure instanceof ApiError && ["auth.expired", "auth.changed", "auth.csrf"].includes(failure.code);
  const content = codeToShow ? (
    <RecoveryCode code={codeToShow} replaced={recover} />
  ) : mode === "register" && closed ? (
    <div className="auth-content">
      <h1>{t.closed}</h1>
      <div className="switch-form">
        <Link href="/">{t.back}</Link>
      </div>
    </div>
  ) : (
    <div className="auth-content">
      <h1>{login ? t.welcome : recover ? t.recover : t.start}</h1>
      <p>{login ? t.introduction : recover ? t.recoveryHint : t.startHint}</p>
      {sessionError && !session && (
        <div role="alert" className="inline-error">
          {sessionError} <Button variant="secondary" onClick={refresh}>{t.retry}</Button>
        </div>
      )}
      <form
        method="post"
        noValidate
        onSubmit={submit}
        onInput={() => {
          setInvalid(null);
          setFailure(null);
        }}
      >
        <Input
          name="username"
          {...validation("username")}
          disabled={pending || externalBusy}
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          maxLength={login ? 254 : 32}
          onChange={() => setChallenge(false)}
          aria-required
          label={login && features?.accountEmail !== false ? t.identifier : t.username}
          placeholder={login && features?.accountEmail !== false ? t.identifier : t.usernameInput}
          description={mode === "register" ? t.usernameHint : undefined}
          leadingIcon={<UserRound size={18} />}
        />
        {recover && (
          <Input
            name="code"
            {...validation("code")}
            disabled={pending || externalBusy}
            autoComplete="one-time-code"
            spellCheck={false}
            autoCapitalize="none"
            label={t.code}
            placeholder={t.enterCode}
            leadingIcon={<KeyRound size={18} />}
            maxLength={128}
            aria-required
          />
        )}
        <div className="password-field">
          <Input
            name="password"
            {...validation("password")}
            disabled={pending || externalBusy}
            type={visible ? "text" : "password"}
            autoComplete={login ? "current-password" : "new-password"}
            label={recover ? t.newPassword : t.password}
            placeholder={login ? t.passwordInput : t.createPassword}
            description={login ? undefined : t.passwordHint}
            leadingIcon={<LockKeyhole size={17} />}
            maxLength={512}
            aria-required
            trailingSlot={
              <button
                type="button"
                className="icon reveal"
                disabled={pending || externalBusy}
                aria-label={visible ? t.hide : t.show}
                onClick={() => setVisible(!visible)}
              >
                {visible ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            }
          />
          {login && !pending && !externalBusy && <Link href="/recover">{t.forgot}</Link>}
        </div>
        {!login && (
          <Input
            name="confirm"
            {...validation("confirm")}
            disabled={pending || externalBusy}
            type={visible ? "text" : "password"}
            autoComplete="new-password"
            leadingIcon={<LockKeyhole size={17} />}
            label={t.confirm}
            placeholder={t.confirmInput}
            maxLength={512}
            aria-required
          />
        )}
        {mode === "register" && session?.registration === "invite" && (
          <Input
            label={t.signupCode}
            name="signupCode"
            {...validation("signupCode")}
            disabled={pending || externalBusy}
            spellCheck={false}
            autoComplete="one-time-code"
            maxLength={128}
            aria-required
          />
        )}
        {challenge && (
          <Input
            name="factor"
            {...validation("factor")}
            disabled={pending || externalBusy}
            autoComplete="one-time-code"
            autoFocus
            spellCheck={false}
            maxLength={64}
            label={t.factor}
            aria-required
          />
        )}
        {invalid || failure ? (
          <div role="alert" id="auth-error" className="inline-error">
            {invalid ? t[invalid] : errorText(failure, t)}
            {stale && (
              <button type="button" onClick={() => window.location.reload()}>
                {t.reload}
              </button>
            )}
          </div>
        ) : null}
        <Button
          className="submit"
          type="submit"
          disabled={!session || !!session.user || externalBusy}
          loading={pending}
          trailingIcon={<ArrowRight size={18} />}
        >
          {login ? t.login : recover ? t.reset : t.register}
        </Button>
      </form>
      {login && <ExternalLogin locked={pending} onBusy={(value) => {
        setExternalBusy(value);
        onBusy?.(value);
      }} />}
      <div className="switch-form">
        {pending || externalBusy ? null : login && closed ? (
          t.closed
        ) : recover ? (
          <Link href="/">
            <ArrowLeft size={15} />
            {t.back}
          </Link>
        ) : (
          <>
            {login ? t.noAccount : t.haveAccount}{" "}
            <Link href={login ? "/register" : "/"}>{login ? t.register : t.login}</Link>
          </>
        )}
      </div>
    </div>
  );
  if (login && !standalone) return content;

  return (
    <main className="auth-page">
      <section className="entry">
        <header>
          <Brand linked={!codeToShow} />
          <Toolbar />
        </header>
        {content}
        <footer>{!codeToShow && <KitLink />}</footer>
      </section>
      <aside className="poster" aria-hidden="true">
        <div className="grid-paper" />
        <Orbit />
        <div className="tagline">
          {slug === "01-kit" ? <>{t.from}<br />{t.to}</> : productName}
        </div>
        <div className="crosses">
          <i />
          <i />
        </div>
      </aside>
    </main>
  );
}
