import { useEffect, useState, type ReactNode } from "react";
import { Check, Copy, Monitor, Smartphone, TriangleAlert } from "lucide-react";
import type { Labels } from "./labels";
import s from "./catalog.module.css";

export function CopyButton({ t, value, children }: { t: Labels; value: string; children?: ReactNode }) {
  const [status, setStatus] = useState("");
  useEffect(() => {
    setStatus("");
  }, [value]);
  useEffect(() => {
    if (!status) return;
    const timer = setTimeout(() => setStatus(""), 2200);
    return () => clearTimeout(timer);
  }, [status]);
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setStatus(t.copied);
    } catch {
      setStatus(t.copyFailed);
    }
  }
  const Icon = !status ? Copy : status === t.copied ? Check : TriangleAlert;
  return (
    <button className={children ? s.token : s.copy} onClick={copy}
      aria-label={children ? `${t.copyToken} ${value}` : undefined}>
      {children}
      <span aria-live="polite"><Icon size={15} />{status || (!children && t.copy)}</span>
    </button>
  );
}

export function PreviewWidth({ t, phone, setPhone }: {
  t: Labels; phone: boolean; setPhone: (phone: boolean) => void;
}) {
  return (
    <div role="group" className={s.width} aria-label={t.screen}>
      <button title={t.wide} aria-label={t.wide} aria-pressed={!phone} onClick={() => setPhone(false)}><Monitor size={17} /></button>
      <button title={t.phone} aria-label={t.phone} aria-pressed={phone} onClick={() => setPhone(true)}><Smartphone size={17} /></button>
    </div>
  );
}
