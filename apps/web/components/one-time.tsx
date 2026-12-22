"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { Button, Dialog, Input } from "@zeroone-delivery/ui";
import type { Model } from "@/lib/api";
import type { Copy } from "@/lib/i18n";

type Receipt = { codes: string[] } | { issued: Model["IssuedKey"] };
const Reveal = createContext<(receipt: Receipt) => void>(() => {
  throw new Error("Missing private session");
});

export function useReveal() {
  return useContext(Reveal);
}

export function ReceiptDialog({ receipt, t, done }: { receipt: Receipt; t: Copy; done: () => void }) {
  useEffect(() => {
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = true;
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, []);
  const key = "issued" in receipt;
  return (
    <Dialog open title={key ? t.apiKey : t.authenticator} closeLabel={t.close} dismissible={false}
      onDismiss={() => {}} actions={<Button onClick={done}>{key ? t.keySaved : t.savedBackups}</Button>}>
      <p>{t.saveBeforeLeaving}</p>
      {key ? (
        <div className="key-result">
          <strong>{receipt.issued.key.name}</strong>
          <p>{t.keyOnce}</p>
          <Input readOnly autoComplete="off" label={t.apiKey} value={receipt.issued.secret}
            onFocus={(e) => e.currentTarget.select()} />
        </div>
      ) : (
        <div className="backup-box">
          <p>{t.backupHint}</p>
          <div className="backup-list">
            {receipt.codes.map((code) => <code key={code}>{code}</code>)}
          </div>
        </div>
      )}
    </Dialog>
  );
}

// Survive route and resource changes, never a different session. No persistent storage.
export function ReceiptBoundary({ t, children }: { t: Copy; children: ReactNode }) {
  const [receipts, setReceipts] = useState<Receipt[]>([]);
  const receipt = receipts[0];
  return (
    <Reveal.Provider value={(next) => setReceipts((pending) => [...pending, next])}>
      {children}
      {receipt && <ReceiptDialog receipt={receipt} t={t} done={() => setReceipts((pending) => pending.slice(1))} />}
    </Reveal.Provider>
  );
}
